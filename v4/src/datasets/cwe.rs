//! Read the publisher's XML directly. Keep only named fields and explicit
//! relations in the projection. Citations cover the entire original element.
use super::{Catalog, Metadata};
use crate::store;
use anyhow::{Context, Result, bail, ensure};
use quick_xml::{
    NsReader, XmlVersion,
    escape::resolve_xml_entity,
    events::{BytesStart, Event},
    name::ResolveResult,
};
use serde::Serialize;
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet};
use time::{Date, format_description::well_known::Iso8601};

pub(super) const PARSER: &str = "tinybrain.cwe.v1";
pub(super) const MAX_BYTES: u64 = 32 * 1024 * 1024;
const NS7: &str = "http://cwe.mitre.org/cwe-7";
const NS8: &str = "http://cwe.mitre.org/cwe-8";
const XHTML: &str = "http://www.w3.org/1999/xhtml";
// Part of the immutable v1 acquisition metadata, including the terms in
// effect when support for these catalogs was added.
const LICENSE: &str = "© 2006–2026, The MITRE Corporation. CWE, CWSS, CWRAF, and the CWE logo are trademarks of The MITRE Corporation. CWE™ is free to use by any organization or individual for any research, development, and/or commercial purposes, per these CWE Terms of Use. Accordingly, The MITRE Corporation hereby grants you a non-exclusive, royalty-free license to use CWE for research, development, and commercial purposes. Any copy you make for such purposes is authorized on the condition that you reproduce MITRE’s copyright designation and this license in any such copy. CWE is a trademark of The MITRE Corporation. Please contact cwe@mitre.org if you require further clarification on this issue. https://cwe.mitre.org/about/termsofuse.html";

#[derive(Serialize)]
pub(super) struct Details {
    date: String,
    xml_namespace: String,
    counts: BTreeMap<String, usize>,
    deprecated: usize,
}

type Fields = BTreeMap<String, String>;

fn required<'a>(fields: &'a Fields, name: &str) -> Result<&'a str> {
    fields
        .get(name)
        .filter(|s| !s.trim().is_empty())
        .map(String::as_str)
        .with_context(|| format!("missing CWE {name}"))
}

pub(super) fn identifier(number: &str) -> Result<String> {
    ensure!(
        (1..=10).contains(&number.len())
            && !number.starts_with('0')
            && number.bytes().all(|b| b.is_ascii_digit()),
        "invalid CWE number"
    );
    Ok(format!("CWE-{number}"))
}

fn header(ns: &str, attrs: &Fields) -> Result<Catalog> {
    let version = required(attrs, "Version")?;
    let date = required(attrs, "Date")?;
    let (major, rest) = version.split_once('.').context("invalid CWE version")?;
    ensure!(
        required(attrs, "Name")? == "CWE"
            && matches!((ns, major), (NS7, "4") | (NS8, "5"))
            && version.len() <= 32
            && rest
                .split('.')
                .all(|s| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit())),
        "unsupported CWE edition or namespace"
    );
    ensure!(
        date.len() == 10
            && Date::parse(date, &Iso8601::DEFAULT).is_ok_and(|d| d.to_string() == date),
        "invalid CWE edition date"
    );
    Ok(Catalog {
        meta: Metadata {
            namespace: "mitre.cwe".into(),
            edition: version.into(),
            license: LICENSE.into(),
            kind: None,
            count: 0,
        },
        records: BTreeMap::new(),
        top10: None,
        csf: None,
        mapping: None,
        stix: None,
        rss: None,
        cwe: Some(Details {
            date: date.into(),
            xml_namespace: ns.into(),
            counts: BTreeMap::new(),
            deprecated: 0,
        }),
    })
}

struct Entry {
    start: usize,
    row: Value,
    description_tag: &'static str,
    links: Vec<Value>,
}

impl Entry {
    fn new(start: usize, group: &str, tag: &str, attrs: &Fields) -> Result<Self> {
        let description_tag = match (group, tag) {
            ("Weaknesses", "Weakness") => "Description",
            ("Categories", "Category") | ("Groupings", "Grouping") => "Summary",
            ("Views", "View") => "Objective",
            _ => bail!("unexpected CWE record type"),
        };
        let name = required(attrs, "Name")?;
        let status = required(attrs, "Status")?;
        ensure!(
            name.len() <= 1024
                && matches!(
                    status,
                    "Deprecated" | "Draft" | "Incomplete" | "Obsolete" | "Stable" | "Usable"
                ),
            "invalid CWE name or status"
        );
        let mut row = json!({"id":identifier(required(attrs,"ID")?)?,"kind":tag.to_ascii_lowercase(),
            "name":name,"status":status});
        for key in ["Abstraction", "Structure", "Type"] {
            if let Some(value) = attrs.get(key) {
                ensure!(value.len() <= 64, "invalid CWE classifier");
                row[key.to_ascii_lowercase()] = json!(value);
            }
        }
        Ok(Self {
            start,
            row,
            description_tag,
            links: Vec::new(),
        })
    }

    fn link(&mut self, tag: &str, attrs: &Fields) -> Result<()> {
        let relation = if tag == "Related_Weakness" {
            let nature = required(attrs, "Nature")?;
            ensure!(
                matches!(
                    nature,
                    "ChildOf"
                        | "ParentOf"
                        | "StartsWith"
                        | "CanFollow"
                        | "CanPrecede"
                        | "RequiredBy"
                        | "Requires"
                        | "CanAlsoBe"
                        | "PeerOf"
                        | "Overlaps"
                ),
                "unknown CWE relationship"
            );
            nature
        } else {
            tag
        };
        let mut link = json!({"relation":relation,"target":identifier(required(attrs,"CWE_ID")?)?,
            "view_id":identifier(required(attrs,"View_ID")?)?});
        if let Some(chain) = attrs.get("Chain_ID") {
            link["chain_id"] = json!(identifier(chain)?);
        }
        if let Some(ordinal) = attrs.get("Ordinal") {
            ensure!(ordinal == "Primary", "invalid CWE ordinal");
            link["ordinal"] = json!(ordinal);
        }
        ensure!(self.links.len() < 512, "too many links in a CWE entry");
        self.links.push(link);
        Ok(())
    }

    fn finish(mut self, bytes: &[u8], end: usize, catalog: &mut Catalog) -> Result<()> {
        let row = &mut self.row;
        let description = row["description"]
            .as_str()
            .context("missing CWE definition")?;
        let name = row["name"].as_str().context("missing CWE name")?;
        row["text"] = json!(format!("{name}\n{description}"));
        let id = row["id"].as_str().context("missing CWE ID")?.to_owned();
        let raw = &bytes[self.start..end];
        row["citation"] =
            json!({"id":id,"offset":self.start,"bytes":raw.len(),"sha256":store::sha256_hex(raw)});
        row["links"] = Value::Array(self.links);
        let details = catalog.cwe.as_mut().context("missing CWE metadata")?;
        let kind = row["kind"].as_str().context("missing CWE kind")?;
        *details.counts.entry(kind.to_owned()).or_default() += 1;
        details.deprecated += usize::from(row["status"] == "Deprecated");
        ensure!(
            catalog.records.insert(id, self.row).is_none(),
            "duplicate CWE ID"
        );
        catalog.meta.count += 1;
        ensure!(catalog.meta.count <= 10_000, "too many CWE entries");
        Ok(())
    }
}

// Only capture text at the record's own definition or mapping usage path.
// Nested XHTML contributes plain text, never executable markup or a URL fetch.
struct Capture {
    depth: usize,
    key: &'static str,
    text: String,
}

#[derive(Default)]
struct Document {
    catalog: Option<Catalog>,
    groups: BTreeSet<String>,
    path: Vec<String>,
    entry: Option<Entry>,
    capture: Option<Capture>,
    links: usize,
}

impl Document {
    fn start(&mut self, ns: &str, tag: &str, attrs: &Fields, start: usize) -> Result<()> {
        let depth = self.path.len();
        ensure!(depth < 64, "CWE XML nesting limit exceeded");
        if depth == 0 {
            ensure!(
                tag == "Weakness_Catalog" && self.catalog.is_none(),
                "expected one CWE catalog"
            );
            self.catalog = Some(header(ns, attrs)?);
        } else {
            let catalog = self.catalog.as_ref().context("missing CWE catalog")?;
            let details = catalog.cwe.as_ref().context("missing CWE metadata")?;
            ensure!(
                ns == details.xml_namespace || (ns == XHTML && depth >= 4),
                "unexpected CWE XML namespace"
            );
            match depth {
                1 => {
                    ensure!(
                        matches!(
                            tag,
                            "Weaknesses" | "Categories" | "Views" | "External_References"
                        ) || (ns == NS8 && tag == "Groupings"),
                        "unexpected CWE section"
                    );
                    ensure!(self.groups.insert(tag.to_owned()), "duplicate CWE section");
                }
                2 if self.path[1] == "External_References" => {
                    ensure!(tag == "External_Reference", "unexpected external reference");
                }
                2 => self.entry = Some(Entry::new(start, &self.path[1], tag, attrs)?),
                _ => self.field(ns, tag, attrs)?,
            }
        }
        self.path.push(tag.into());
        Ok(())
    }

    fn field(&mut self, ns: &str, tag: &str, attrs: &Fields) -> Result<()> {
        if let Some(capture) = &mut self.capture {
            ensure!(
                ns == XHTML && capture.key == "description",
                "unexpected definition markup"
            );
            return self.text(" ");
        }
        let Some(entry) = &mut self.entry else {
            return Ok(());
        };
        let depth = self.path.len();
        let parent = self.path[depth - 1].as_str();
        let key = match (depth, parent, tag) {
            (3, _, _) if tag == entry.description_tag => "description",
            (4, "Mapping_Notes", "Usage") if ns != XHTML => "mapping_usage",
            (4, "Related_Weaknesses" | "Relationships" | "Members", _) => {
                let valid = matches!(
                    (self.path[2].as_str(), parent, tag),
                    ("Weakness", "Related_Weaknesses", "Related_Weakness")
                        | (
                            "Category" | "Grouping",
                            "Relationships",
                            "Has_Member" | "Member_Of"
                        )
                        | ("View", "Members", "Has_Member" | "Member_Of")
                );
                ensure!(valid && ns != XHTML, "invalid CWE relationship path");
                self.links += 1;
                ensure!(self.links <= 50_000, "too many CWE links");
                return entry.link(tag, attrs);
            }
            _ => return Ok(()),
        };
        ensure!(
            entry.row.get(key).is_none(),
            "duplicate CWE definition field"
        );
        self.capture = Some(Capture {
            depth: depth + 1,
            key,
            text: String::new(),
        });
        Ok(())
    }

    fn text(&mut self, text: &str) -> Result<()> {
        if let Some(capture) = &mut self.capture {
            ensure!(
                capture.text.len() + text.len() <= 16 * 1024,
                "CWE definition too long"
            );
            capture.text.push_str(text);
        } else if self.path.len() <= 3 {
            ensure!(text.trim().is_empty(), "unexpected text outside CWE fields");
        }
        Ok(())
    }

    fn end(&mut self, bytes: &[u8], end: usize) -> Result<()> {
        if let Some(capture) = &mut self.capture {
            if self.path.len() == capture.depth {
                let value = capture
                    .text
                    .split_whitespace()
                    .collect::<Vec<_>>()
                    .join(" ");
                ensure!(!value.is_empty(), "empty CWE field");
                if capture.key == "mapping_usage" {
                    ensure!(
                        matches!(
                            value.as_str(),
                            "Allowed" | "Allowed-with-Review" | "Prohibited" | "Discouraged"
                        ),
                        "invalid CWE mapping usage"
                    );
                }
                self.entry.as_mut().context("missing CWE entry")?.row[capture.key] = json!(value);
                self.capture = None;
            } else {
                self.text(" ")?;
            }
        }
        if self.path.len() == 3
            && let Some(entry) = self.entry.take()
        {
            entry.finish(
                bytes,
                end,
                self.catalog.as_mut().context("missing CWE catalog")?,
            )?;
        }
        self.path.pop().context("unexpected end tag")?;
        Ok(())
    }
}

fn xml_char(c: char) -> bool {
    matches!(c, '\t' | '\n' | '\r' | ' '..='\u{d7ff}' | '\u{e000}'..='\u{fffd}' | '\u{10000}'..='\u{10ffff}')
}

fn fields(reader: &NsReader<&[u8]>, element: &BytesStart<'_>, project: bool) -> Result<Fields> {
    let mut fields = Fields::new();
    ensure!(element.len() <= 16 * 1024, "oversized XML tag");
    for (index, attr) in element.attributes().enumerate() {
        ensure!(index < 64, "too many XML attributes");
        let attr = attr.context("invalid XML attribute")?;
        let key = std::str::from_utf8(attr.key.as_ref())?;
        ensure!(!attr.value.contains(&b'<'), "invalid XML attribute value");
        let value = attr
            .normalized_value(XmlVersion::Explicit1_0)
            .context("invalid XML attribute reference")?;
        ensure!(
            value.chars().all(xml_char),
            "invalid XML attribute character"
        );
        if key != "xmlns" && !key.starts_with("xmlns:") {
            ensure!(
                !matches!(
                    reader.resolver().resolve_attribute(attr.key).0,
                    ResolveResult::Unknown(_)
                ),
                "undeclared XML attribute prefix"
            );
            if project && !key.contains(':') {
                fields.insert(key.to_owned(), value.into_owned());
            }
        }
    }
    Ok(fields)
}

pub(super) fn parse(bytes: &[u8]) -> Result<Catalog> {
    ensure!(
        bytes.len() as u64 <= MAX_BYTES,
        "CWE catalog exceeds 32 MiB"
    );
    let raw = std::str::from_utf8(bytes).context("expected UTF-8 CWE XML")?;
    ensure!(raw.chars().all(xml_char), "invalid XML character");
    let input = raw.strip_prefix('\u{feff}').unwrap_or(raw);
    let skip = raw.len() - input.len();
    let mut reader = NsReader::from_str(input);
    reader.config_mut().expand_empty_elements = true;
    reader.config_mut().check_comments = true;
    let mut doc = Document::default();
    loop {
        let start = reader.buffer_position() as usize;
        let event = reader.read_event().context("malformed CWE XML")?;
        match event {
            Event::Start(e) => {
                let ResolveResult::Bound(ns) = reader.resolver().resolve_element(e.name()).0 else {
                    bail!("missing CWE XML namespace")
                };
                let attrs = fields(&reader, &e, matches!(doc.path.len(), 0 | 2 | 4))?;
                doc.start(
                    std::str::from_utf8(ns.as_ref())?,
                    std::str::from_utf8(e.local_name().as_ref())?,
                    &attrs,
                    start + skip,
                )?;
            }
            Event::End(_) => doc.end(bytes, reader.buffer_position() as usize + skip)?,
            Event::Text(t) => {
                let text = t.xml10_content()?;
                ensure!(!text.contains("]]>"), "invalid XML text");
                doc.text(&text)?;
            }
            Event::CData(t) => {
                ensure!(!doc.path.is_empty(), "CDATA outside CWE catalog");
                doc.text(&t.xml10_content()?)?;
            }
            Event::GeneralRef(r) => {
                ensure!(!doc.path.is_empty(), "reference outside CWE catalog");
                if let Some(c) = r
                    .resolve_char_ref()
                    .context("invalid CWE character reference")?
                {
                    ensure!(xml_char(c), "invalid XML character reference");
                    doc.text(c.encode_utf8(&mut [0; 4]))?;
                } else {
                    doc.text(resolve_xml_entity(&r.decode()?).context("unknown XML entity")?)?;
                }
            }
            Event::Comment(_) => {}
            Event::Decl(d) => {
                ensure!(
                    start == 0
                        && d.version()?.as_ref() == b"1.0"
                        && d.encoding()
                            .transpose()?
                            .is_none_or(|v| v.eq_ignore_ascii_case(b"UTF-8")),
                    "expected UTF-8 XML 1.0"
                );
            }
            Event::Eof => break,
            Event::DocType(_) | Event::PI(_) | Event::Empty(_) => {
                bail!("unsupported CWE XML markup")
            }
        }
    }
    ensure!(doc.path.is_empty(), "truncated CWE catalog");
    let catalog = doc.catalog.context("missing CWE catalog")?;
    ensure!(
        catalog.records.values().any(|r| r["kind"] == "weakness"),
        "missing CWE weaknesses"
    );
    Ok(catalog)
}

#[cfg(test)]
mod tests {
    use super::*;

    const ENTRY: &str = r#"<w:Weakness ID="42" Name="A &amp; B" Status="Incomplete" Structure="Simple" Abstraction="Base"><w:Description>Sample &lt;tag&gt; &#x394; <![CDATA[&value]]></w:Description><w:Related_Weaknesses><w:Related_Weakness Nature="ChildOf" CWE_ID="50" View_ID="10"/><w:Related_Weakness Nature="ChildOf" CWE_ID="50" View_ID="11" Ordinal="Primary"/></w:Related_Weaknesses></w:Weakness>"#;

    fn document(entry: &str) -> String {
        format!(
            r#"<w:Weakness_Catalog xmlns:w="{NS8}" Name="CWE" Version="5.1" Date="2026-12-16"><w:Weaknesses>{entry}</w:Weaknesses></w:Weakness_Catalog>"#
        )
    }

    #[test]
    fn prefixed_entries_keep_the_original_span_and_each_view() -> Result<()> {
        let xml = format!(
            "\u{feff}<?xml version=\"1.0\"?>\r\n<!-- Δ -->{}",
            document(ENTRY)
        );
        let catalog = parse(xml.as_bytes())?;
        let row = &catalog.records["CWE-42"];
        assert_eq!(row["name"], "A & B");
        assert_eq!(row["description"], "Sample <tag> Δ &value");
        assert_eq!(row["links"][0]["target"], "CWE-50");
        assert_eq!(row["links"][0]["view_id"], "CWE-10");
        assert_eq!(row["links"][1]["view_id"], "CWE-11");
        assert_eq!(row["citation"]["offset"], xml.find(ENTRY).unwrap());
        assert_eq!(row["citation"]["bytes"], ENTRY.len());
        assert_eq!(
            row["citation"]["sha256"],
            store::sha256_hex(ENTRY.as_bytes())
        );
        Ok(())
    }

    #[test]
    fn reject_malformed_fields_and_unsupported_markup() {
        let valid = document(ENTRY);
        for bad in [
            format!("{valid}{valid}"),
            format!("<!DOCTYPE doc [<!ENTITY sample 'text'>]>{valid}"),
            format!("<?xml-stylesheet href='file.xml'?>{valid}"),
            valid.replace("5.1", "4.21"),
            valid.replace("2026-12-16", "2026-02-29"),
            valid.replace("ID=\"42\"", "ID=\"042\""),
            valid.replace("ID=\"42\"", "ID=\"42\" ID=\"7\""),
            valid.replace("ID=\"42\"", "other:ID=\"42\""),
            valid.replace("w:Description>", "Description>"),
            valid.replace("Sample", "&unknown;"),
            valid.replace("Sample", "&#1;"),
            valid.replace("Sample", "&#0;"),
            valid.replace("Sample", "\u{1}"),
            valid.replace("Sample", &"x".repeat(16 * 1024)),
            valid.replace("ChildOf", "UnknownRelation"),
            valid.replace("View_ID", "Not_A_View"),
            valid.replace("Primary", "BadOrdinal"),
            document(&format!("{ENTRY}{ENTRY}")),
            document(&format!(
                "{}{}{}",
                "<w:Tag>".repeat(65),
                ENTRY,
                "</w:Tag>".repeat(65)
            )),
        ] {
            assert!(parse(bad.as_bytes()).is_err(), "accepted invalid catalog");
        }
    }

    #[test]
    fn view_text_excludes_nested_audience_description() -> Result<()> {
        let view = r#"<w:Views><w:View ID="10" Name="Examples" Status="Obsolete" Type="Graph">
            <w:Objective xmlns:x="http://www.w3.org/1999/xhtml"><x:p>Some</x:p><x:p>text.</x:p></w:Objective>
            <w:Audience><w:Stakeholder><w:Description>Other</w:Description></w:Stakeholder></w:Audience>
            <w:Members><w:Has_Member CWE_ID="42" View_ID="10"/></w:Members>
            <w:Mapping_Notes><w:Usage>Prohibited</w:Usage></w:Mapping_Notes>
            </w:View></w:Views>"#;
        let data = document(ENTRY).replace(
            "</w:Weakness_Catalog>",
            &format!("{view}</w:Weakness_Catalog>"),
        );
        let catalog = parse(data.as_bytes())?;
        let row = &catalog.records["CWE-10"];
        assert_eq!(row["description"], "Some text.");
        assert_eq!(row["links"][0]["relation"], "Has_Member");
        assert_eq!(row["mapping_usage"], "Prohibited");
        assert_eq!(catalog.cwe.unwrap().deprecated, 0);
        assert!(parse(data.replace("Prohibited", "Bogus").as_bytes()).is_err());
        Ok(())
    }
}
