//! Preserve RSS 2.0 notifications as publisher claims. Links and embedded HTML
//! remain data. Only unqualified core fields at their expected depth are read.
use super::{Catalog, Metadata, catalog::MAX_BYTES};
use crate::store;
use anyhow::{Context, Result, bail, ensure};
use quick_xml::{
    NsReader, XmlVersion,
    escape::resolve_xml_entity,
    events::{BytesStart, Event},
    name::ResolveResult,
};
use serde::Serialize;
use serde_json::json;
use std::collections::BTreeMap;
use time::{
    OffsetDateTime, UtcOffset,
    format_description::well_known::{Rfc2822, Rfc3339},
};

pub(super) const PARSER: &str = "tinybrain.rss.v1";
const MAX_FIELD: usize = 16 * 1024;
const MAX_ITEMS: usize = 10_000;

#[derive(Serialize)]
pub(super) struct Details {
    title: String,
    link: String,
    description: String,
    language: Option<String>,
    copyright: Option<String>,
    pub_date: Option<String>,
    published_utc: Option<String>,
    last_build_date: Option<String>,
    last_build_utc: Option<String>,
    undated_items: usize,
}

type Fields = BTreeMap<String, String>;

fn required<'a>(fields: &'a Fields, name: &str) -> Result<&'a str> {
    fields
        .get(name)
        .filter(|s| !s.is_empty())
        .map(String::as_str)
        .with_context(|| format!("missing RSS {name}"))
}

fn utc(date: Option<&String>) -> Result<Option<String>> {
    let Some(date) = date else { return Ok(None) };
    ensure!(date.len() <= 128 && date.is_ascii(), "invalid RSS date");
    // Require an explicit zone before any optional trailing RFC 822 comment.
    // The RFC 2822 parser maps unknown military letters to zero offset.
    let prefix = date.split('(').next().unwrap_or_default().trim_end();
    let zone = prefix
        .split_ascii_whitespace()
        .next_back()
        .context("missing RSS zone")?;
    let named = matches!(zone.len(), 2 | 3) && zone.bytes().all(|b| b.is_ascii_alphabetic());
    let numeric = zone.len() == 5
        && zone.starts_with(['+', '-'])
        && zone[1..].bytes().all(|b| b.is_ascii_digit());
    ensure!(
        named || numeric || zone.eq_ignore_ascii_case("Z"),
        "invalid RSS zone"
    );
    let mut value = date.to_owned();
    if ["UTC", "UT", "Z"]
        .iter()
        .any(|v| zone.eq_ignore_ascii_case(v))
    {
        value.replace_range(prefix.len() - zone.len()..prefix.len(), "GMT");
    }
    let mut parsed = OffsetDateTime::parse(&value, &Rfc2822).context("invalid RSS date")?;
    if let Some((day, _)) = prefix.split_once(',') {
        ensure!(
            day.eq_ignore_ascii_case(&parsed.weekday().to_string()[..3]),
            "inconsistent RSS weekday"
        );
    }
    ensure!(
        parsed.offset().whole_hours().abs() < 24,
        "invalid RSS offset"
    );
    // The RFC parser stores the offset sign in the hour. Preserve a
    // negative sub-hour offset even when that hour is zero.
    if zone.starts_with("-00") && parsed.offset().is_positive() {
        parsed = parsed.replace_offset(-parsed.offset());
    }
    let instant = parsed
        .checked_to_offset(UtcOffset::UTC)
        .context("RSS date out of range")?;
    Ok(Some(instant.format(&Rfc3339)?))
}

#[derive(Default)]
struct Entry {
    start: usize,
    fields: Fields,
    categories: Vec<String>,
    source_url: Option<String>,
}

impl Entry {
    fn finish(self, catalog: &mut Catalog, bytes: &[u8], end: usize) -> Result<()> {
        let raw = &bytes[self.start..end];
        ensure!(raw.len() <= 128 * 1024, "RSS item exceeds 128 KiB");
        let fields = self.fields;
        ensure!(
            ["title", "description"]
                .iter()
                .any(|k| fields.get(*k).is_some_and(|v| !v.is_empty())),
            "RSS item requires a title or description"
        );
        let key = if fields.contains_key("guid") {
            "guid"
        } else {
            "link"
        };
        let identity = required(&fields, key)?;
        // Include the basis so a GUID cannot collide with another item's link.
        let encoded = serde_json::to_vec(&(&catalog.meta.namespace, key, identity))?;
        let id = format!("rss-{}", store::sha256_hex(&encoded));
        let date = utc(fields.get("pubDate"))?;
        let text = fields
            .values()
            .chain(&self.categories)
            .chain(&self.source_url)
            .chain(&date)
            .map(String::as_str)
            .collect::<Vec<_>>()
            .join("\n");
        let source = if let Some(url) = self.source_url {
            Some(json!({"url": url, "title": required(&fields, "source")?}))
        } else {
            None
        };
        let row = json!({
            "id": id, "kind": "rss-item", "identity_source": key, "text": text,
            "title": fields.get("title"), "description": fields.get("description"),
            "guid": fields.get("guid"), "link": fields.get("link"),
            "pub_date": fields.get("pubDate"), "published_utc": date,
            "author": fields.get("author"), "categories": self.categories,
            "source": source, "links": [],
            "citation": {"id": id, "offset": self.start, "bytes": raw.len(),
                         "sha256": store::sha256_hex(raw)}
        });
        ensure!(
            serde_json::to_vec(&row)?.len() <= 64 * 1024,
            "RSS record exceeds 64 KiB"
        );
        ensure!(
            catalog.records.insert(id, row).is_none(),
            "duplicate RSS item identity"
        );
        Ok(())
    }
}

enum Node {
    Rss,
    Channel,
    Item(Entry),
    Field(String, String),
    Ignored,
}

#[derive(Default)]
struct Document {
    root_seen: bool,
    channel_seen: bool,
    channel: Fields,
    stack: Vec<Node>,
}

impl Document {
    fn start(&mut self, tag: &str, extension: bool, attrs: Fields, start: usize) -> Result<()> {
        use Node::*;
        ensure!(self.stack.len() < 32, "RSS XML nesting limit exceeded");
        let node = match self.stack.last_mut() {
            None => {
                ensure!(
                    !self.root_seen
                        && !extension
                        && tag == "rss"
                        && required(&attrs, "version")? == "2.0",
                    "expected a single RSS 2.0 document"
                );
                self.root_seen = true;
                Rss
            }
            Some(Rss) => {
                ensure!(
                    !self.channel_seen && !extension && tag == "channel",
                    "expected one RSS channel"
                );
                self.channel_seen = true;
                Channel
            }
            Some(Field(..)) => bail!("unexpected markup inside RSS field"),
            Some(Ignored) => Ignored,
            _ if extension => Ignored,
            Some(Channel) => match tag {
                "title" | "link" | "description" | "language" | "copyright" | "pubDate"
                | "lastBuildDate" => Field(tag.to_owned(), String::new()),
                "item" => Item(Entry {
                    start,
                    ..Default::default()
                }),
                "managingEditor" | "webMaster" | "category" | "generator" | "docs" | "cloud"
                | "ttl" | "image" | "rating" | "textInput" | "skipHours" | "skipDays" => Ignored,
                _ => bail!("unexpected RSS channel element"),
            },
            Some(Item(item)) => match tag {
                "title" | "link" | "description" | "guid" | "author" | "category" | "pubDate"
                | "source" => {
                    if tag == "source" {
                        item.source_url = Some(required(&attrs, "url")?.into());
                    }
                    Field(tag.to_owned(), String::new())
                }
                "comments" | "enclosure" => Ignored,
                _ => bail!("unexpected RSS item element"),
            },
        };
        self.stack.push(node);
        Ok(())
    }

    fn text(&mut self, value: &str) -> Result<()> {
        match self.stack.last_mut() {
            Some(Node::Field(_, text)) => {
                ensure!(text.len() + value.len() <= MAX_FIELD, "oversized RSS field");
                text.push_str(value);
            }
            Some(Node::Ignored) => {}
            _ => ensure!(
                value.trim().is_empty(),
                "unexpected text outside RSS fields"
            ),
        }
        Ok(())
    }

    fn end(&mut self, catalog: &mut Catalog, bytes: &[u8], end: usize) -> Result<()> {
        match self.stack.pop().context("unexpected RSS end tag")? {
            Node::Field(name, text) => {
                let value = text.trim().to_owned();
                let fields = match self.stack.last_mut() {
                    Some(Node::Item(item)) if name == "category" => {
                        ensure!(item.categories.len() < 64, "too many RSS categories");
                        ensure!((1..=256).contains(&value.len()), "invalid RSS category");
                        item.categories.push(value);
                        return Ok(());
                    }
                    Some(Node::Item(item)) => &mut item.fields,
                    Some(Node::Channel) => &mut self.channel,
                    _ => bail!("unexpected RSS field"),
                };
                ensure!(fields.insert(name, value).is_none(), "duplicate RSS field");
            }
            Node::Item(item) => {
                ensure!(catalog.records.len() < MAX_ITEMS, "too many RSS items");
                item.finish(catalog, bytes, end)?;
            }
            _ => {}
        }
        Ok(())
    }

    fn finish(mut self, mut catalog: Catalog) -> Result<Catalog> {
        ensure!(
            self.stack.is_empty() && self.channel_seen,
            "missing or incomplete RSS channel"
        );
        let fields = &mut self.channel;
        catalog.meta.count = catalog.records.len();
        catalog.rss = Some(Details {
            title: required(fields, "title")?.into(),
            link: required(fields, "link")?.into(),
            description: fields
                .remove("description")
                .context("missing RSS channel description")?,
            language: fields.remove("language"),
            copyright: fields.remove("copyright"),
            published_utc: utc(fields.get("pubDate"))?,
            pub_date: fields.remove("pubDate"),
            last_build_utc: utc(fields.get("lastBuildDate"))?,
            last_build_date: fields.remove("lastBuildDate"),
            undated_items: catalog
                .records
                .values()
                .filter(|r| r["pub_date"].is_null())
                .count(),
        });
        Ok(catalog)
    }
}

fn xml_char(c: char) -> bool {
    matches!(c, '\t' | '\n' | '\r' | ' '..='\u{d7ff}' | '\u{e000}'..='\u{fffd}' | '\u{10000}'..='\u{10ffff}')
}

fn attributes(reader: &NsReader<&[u8]>, element: &BytesStart<'_>) -> Result<Fields> {
    ensure!(element.len() <= MAX_FIELD, "oversized RSS XML tag");
    let mut attrs = Fields::new();
    for (i, attr) in element.attributes().enumerate() {
        ensure!(i < 64, "too many RSS XML attributes");
        let attr = attr.map_err(|_| anyhow::anyhow!("invalid RSS XML attribute"))?;
        ensure!(
            !attr.value.contains(&b'<'),
            "invalid RSS XML attribute value"
        );
        let value = attr
            .normalized_value(XmlVersion::Explicit1_0)
            .map_err(|_| anyhow::anyhow!("invalid RSS XML attribute reference"))?;
        ensure!(
            value.chars().all(xml_char),
            "invalid RSS XML attribute character"
        );
        let key = std::str::from_utf8(attr.key.as_ref())?;
        if key != "xmlns" && !key.starts_with("xmlns:") {
            ensure!(
                !matches!(
                    reader.resolver().resolve_attribute(attr.key).0,
                    ResolveResult::Unknown(_)
                ),
                "undeclared RSS XML attribute prefix"
            );
            if matches!(key, "version" | "url") {
                attrs.insert(key.to_owned(), value.trim().to_owned());
            }
        }
    }
    Ok(attrs)
}

// The quick-xml declaration accessors return just the first value. Inspect
// all attributes to reject duplicates and unsupported encodings.
fn valid_declaration(text: &str) -> bool {
    if text.len() > MAX_FIELD || !text.starts_with("xml") {
        return false;
    }
    let declaration = BytesStart::from_content(text, 3);
    let mut version = false;
    for (i, attr) in declaration.attributes().enumerate() {
        let Ok(attr) = attr else { return false };
        match (i, attr.key.as_ref(), attr.value.as_ref()) {
            (0, b"version", b"1.0") => version = true,
            (1, b"encoding", value) if value.eq_ignore_ascii_case(b"UTF-8") => {}
            (1 | 2, b"standalone", b"yes" | b"no") => {}
            _ => return false,
        }
    }
    version
}

pub(super) fn parse(bytes: &[u8], meta: Metadata) -> Result<Catalog> {
    ensure!(bytes.len() as u64 <= MAX_BYTES, "RSS feed exceeds 4 MiB");
    let mut catalog = Catalog::empty(meta.namespace, meta.edition, meta.license, None)?;
    let raw = std::str::from_utf8(bytes).context("expected UTF-8 RSS XML")?;
    ensure!(raw.chars().all(xml_char), "invalid XML character");
    let input = raw.strip_prefix('\u{feff}').unwrap_or(raw);
    let skip = raw.len() - input.len();
    let mut reader = NsReader::from_str(input);
    reader.config_mut().expand_empty_elements = true;
    reader.config_mut().check_comments = true;
    let mut doc = Document::default();
    loop {
        let start = reader.buffer_position() as usize;
        let event = reader
            .read_event()
            .map_err(|_| anyhow::anyhow!("malformed RSS XML at byte {}", start + skip))?;
        match event {
            Event::Start(e) => {
                let extension = match reader.resolver().resolve_element(e.name()).0 {
                    ResolveResult::Unbound => false,
                    ResolveResult::Bound(_) => true,
                    ResolveResult::Unknown(_) => bail!("undeclared RSS XML namespace"),
                };
                doc.start(
                    std::str::from_utf8(e.name().as_ref())?,
                    extension,
                    attributes(&reader, &e)?,
                    start + skip,
                )?;
            }
            Event::End(_) => doc.end(
                &mut catalog,
                bytes,
                reader.buffer_position() as usize + skip,
            )?,
            Event::Text(t) => {
                let text = t.xml10_content()?;
                ensure!(!text.contains("]]>"), "invalid RSS XML text");
                doc.text(&text)?;
            }
            Event::CData(t) => {
                ensure!(!doc.stack.is_empty(), "CDATA outside RSS document");
                doc.text(&t.xml10_content()?)?;
            }
            Event::GeneralRef(r) => {
                ensure!(!doc.stack.is_empty(), "reference outside RSS document");
                if let Some(c) = r
                    .resolve_char_ref()
                    .context("invalid RSS character reference")?
                {
                    ensure!(xml_char(c), "invalid XML character reference");
                    doc.text(c.encode_utf8(&mut [0; 4]))?;
                } else {
                    doc.text(resolve_xml_entity(&r.decode()?).context("unknown RSS XML entity")?)?;
                }
            }
            Event::Comment(_) => {}
            Event::Decl(d) => {
                ensure!(
                    start == 0 && valid_declaration(std::str::from_utf8(&d)?),
                    "expected UTF-8 XML 1.0"
                );
            }
            Event::Eof => break,
            Event::DocType(_) | Event::PI(_) | Event::Empty(_) => {
                bail!("unsupported RSS XML markup")
            }
        }
    }
    doc.finish(catalog)
}

#[cfg(test)]
mod tests {
    use super::*;

    const ITEM: &str = r#"<item>
        <guid isPermaLink="false">id &amp; &#x394;</guid>
        <title>New &lt;text&gt;</title>
        <description><![CDATA[Read <b>this</b>.]]></description>
        <pubDate>29 Feb 2024 23:00:00 -0500</pubDate>
        <category>A</category><category>B</category>
        <source url="https://example.invalid/?a=1&amp;b=2">Original</source>
        <atom:link href="https://example.invalid/post"/>
        <atom:extra><title>Ignored</title><item/></atom:extra>
    </item>"#;

    fn document(items: &str) -> String {
        format!(
            r#"<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>
            <title>Alerts &#x394;</title><link>https://example.invalid/</link>
            <description>Updates</description><lastBuildDate>Fri, 01 Mar 2024 04:00 UTC</lastBuildDate>
            {items}</channel></rss>"#
        )
    }

    fn feed(xml: &str) -> Result<Catalog> {
        let mut meta = Catalog::empty("sample".into(), "1".into(), "Internal".into(), None)?.meta;
        meta.count = 123;
        parse(xml.as_bytes(), meta)
    }

    #[test]
    fn channel_items_and_exact_xml_offsets() -> Result<()> {
        let xml = format!(
            "\u{feff}<?xml version=\"1.0\"?>\r\n<!-- test -->{}",
            document(ITEM)
        );
        let catalog = feed(&xml)?;
        assert_eq!(catalog.meta.count, 1);
        let info = catalog.rss.unwrap();
        assert_eq!(info.title, "Alerts Δ");
        assert_eq!(info.last_build_utc.as_deref(), Some("2024-03-01T04:00:00Z"));
        assert_eq!(info.undated_items, 0);
        let id = format!(
            "rss-{}",
            store::sha256_hex(r#"["sample","guid","id & Δ"]"#.as_bytes())
        );
        let row = &catalog.records[&id];
        assert_eq!(row["id"], id);
        assert_eq!(row["kind"], "rss-item");
        assert_eq!(row["identity_source"], "guid");
        assert_eq!(row["title"], "New <text>");
        assert_eq!(row["description"], "Read <b>this</b>.");
        assert_eq!(row["published_utc"], "2024-03-01T04:00:00Z");
        assert_eq!(row["categories"], json!(["A", "B"]));
        assert_eq!(
            row["source"],
            json!({"url":"https://example.invalid/?a=1&b=2","title":"Original"})
        );
        assert!(row["link"].is_null());
        assert_eq!(row["citation"]["offset"], xml.find(ITEM).unwrap());
        assert_eq!(row["citation"]["bytes"], ITEM.len());
        assert_eq!(
            row["citation"]["sha256"],
            store::sha256_hex(ITEM.as_bytes())
        );
        Ok(())
    }

    #[test]
    fn undated_fallback_identity_survives_corrections_and_reordering() -> Result<()> {
        let fallback = "<item><description>Notice</description><link>id &amp; Δ</link></item>";
        let first = feed(&document(&format!("{fallback}{ITEM}")))?;
        let updated = feed(&document(
            &format!("{ITEM}{fallback}").replace("Notice", "Revised"),
        ))?;
        assert_eq!(first.meta.count, 2);
        assert_eq!(first.rss.unwrap().undated_items, 1);
        assert!(first.records.keys().eq(updated.records.keys()));
        let id = format!(
            "rss-{}",
            store::sha256_hex(r#"["sample","link","id & Δ"]"#.as_bytes())
        );
        let row = &first.records[&id];
        assert!(row["pub_date"].is_null() && row["published_utc"].is_null());
        assert_eq!(row["identity_source"], "link");
        assert_ne!(
            row["citation"]["sha256"],
            updated.records[&id]["citation"]["sha256"]
        );
        assert_eq!(feed(&document(""))?.meta.count, 0);
        Ok(())
    }

    #[test]
    fn handle_offsets_without_guessing_invalid_dates() -> Result<()> {
        for (zone, expected) in [
            ("GMT", "2024-01-01T00:00:00Z"),
            ("UTC", "2024-01-01T00:00:00Z"),
            ("Z (UTC)", "2024-01-01T00:00:00Z"),
            ("-0030", "2024-01-01T00:30:00Z"),
            ("-0030 (local)", "2024-01-01T00:30:00Z"),
            ("+0530", "2023-12-31T18:30:00Z"),
        ] {
            let date = format!("Mon, 01 Jan 2024 00:00:00 {zone}");
            assert_eq!(utc(Some(&date))?.as_deref(), Some(expected));
        }
        for date in [
            "Mon, 01 Jan 2024 00:00:00",
            "29 Feb 2023 23:59:59 GMT",
            "1 Jan 2024 12:00:00 +2400",
            "1 Jan 2024 12:00:00 X",
            "1 Jan 2024 12:00:00 (ambiguous) -0030",
            "Tue, 01 Jan 2024 12:00:00 +0000",
            "1 Jan 2024 24:00:00 +0000",
            "31 Dec 9999 23:59:59 -0100",
        ] {
            assert!(utc(Some(&date.to_owned())).is_err());
        }
        Ok(())
    }

    #[test]
    fn reject_invalid_markup_and_ambiguous_notifications() {
        let xml = document(ITEM);
        for bad in [
            format!("{xml}{xml}"),
            format!("<!DOCTYPE rss [<!ENTITY a 'replace'>]>{xml}"),
            format!("<?xml-stylesheet href='feed.css'?>{xml}"),
            format!("<?xml version='1.0' encoding='UTF-16'?>{xml}"),
            format!("<?xml version='1.0' encoding='UTF-8' encoding='UTF-16'?>{xml}"),
            format!("<?xml version='1.0' standalone='maybe'?>{xml}"),
            format!("<?xml version='1.0' broken?>{xml}"),
            xml.replace("2.0", "0.91"),
            xml.replace("<channel>", "<channel/><channel>"),
            xml.replace("atom:link", "other:link"),
            xml.replace("Updates", "&unknown;"),
            xml.replace("Updates", "&#1;"),
            xml.replace("Updates", "<p>Nested markup</p>"),
            xml.replace("Updates", &"a".repeat(MAX_FIELD + 1)),
            xml.replace("Ignored", &"a".repeat(128 * 1024)),
            xml.replace(
                "Ignored",
                &format!("{}{}", "<x>".repeat(32), "</x>".repeat(32)),
            ),
            xml.replace("Ignored", "&unknown;"),
            xml.replace("url=", "href="),
            xml.replace("23:00:00", "24:00:00"),
            xml.replace("<category>A", "<category>"),
            xml.replace("<category>A", &format!("<category>{}", "a".repeat(257))),
            xml.replace("<guid ", "<guid>second</guid><guid "),
            xml.replace(
                "<category>A</category>",
                &"<category>A</category>".repeat(64),
            ),
            document("<item><title>No identity</title></item>"),
            document("<item><guid>Empty</guid></item>"),
            document(&format!("{ITEM}{ITEM}")),
        ] {
            assert!(
                feed(&bad).is_err(),
                "unexpected success for {} bytes",
                bad.len()
            );
        }
    }
}
