//! OWASP Top 10 2025, English category articles. Only explicit, numbered
//! links in each final mapping list are claims. Keep the publisher label
//! separate from whichever CWE edition the caller chooses to consult.
use super::{
    Catalog, Edition, Publication, citation, cwe,
    query::{page, validate_page},
};
use crate::{artifacts, platform, store};
use anyhow::{Context, Result, ensure};
use helix_db::Client;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, BTreeSet},
    io::{Read, Write},
    path::{Path, PathBuf},
};

pub(super) const PARSER: &str = "tinybrain.owasp-top10.v1";
const LICENSE: &str = "OWASP Top 10 Project, 2025, English. https://github.com/OWASP/Top10 CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/). The snapshot frames the supplied files unchanged. Titles and explicit mappings are extracted. Attribute the project, identify changes and share adaptations under compatible terms.";
const MAX_PAGE: usize = 256 * 1024;
const FILES: [&str; 10] = [
    "A01_2025-Broken_Access_Control.md",
    "A02_2025-Security_Misconfiguration.md",
    "A03_2025-Software_Supply_Chain_Failures.md",
    "A04_2025-Cryptographic_Failures.md",
    "A05_2025-Injection.md",
    "A06_2025-Insecure_Design.md",
    "A07_2025-Authentication_Failures.md",
    "A08_2025-Software_or_Data_Integrity_Failures.md",
    "A09_2025-Security_Logging_and_Alerting_Failures.md",
    "A10_2025-Mishandling_of_Exceptional_Conditions.md",
];

#[derive(clap::Args)]
pub(crate) struct Input {
    #[command(flatten)]
    publication: Publication,
    /// Local OWASP 2025/docs/en directory containing all ten category pages.
    #[arg(
        long,
        requires = "commit",
        conflicts_with = "file",
        required_unless_present = "file"
    )]
    directory: Option<PathBuf>,
    /// Source revision asserted by the caller, 40 lowercase hexadecimal digits.
    #[arg(long, requires = "directory")]
    commit: Option<String>,
    /// Alternatively, reimport an exact bundle previously saved with artifact get.
    #[arg(long)]
    file: Option<PathBuf>,
}

impl Input {
    pub(super) fn import(self, path: &Path) -> impl Future<Output = Result<Value>> {
        self.publication.publish(
            path,
            PARSER,
            move || match (self.directory, self.commit, self.file) {
                (Some(dir), Some(commit), None) => bundle(&dir, &commit),
                (None, None, Some(file)) => super::read_file(&file, PARSER),
                _ => anyhow::bail!("select a directory and commit, or a saved Top 10 bundle"),
            },
            parse,
        )
    }
}

fn check_commit(commit: &str) -> Result<()> {
    ensure!(
        commit.len() == 40
            && commit
                .bytes()
                .all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c)),
        "expected a 40-digit lowercase hexadecimal OWASP commit"
    );
    Ok(())
}

// Length framing keeps every byte, including line endings and missing final
// newlines. Both import paths validate the same bytes before any notebook I/O.
fn bundle(dir: &Path, commit: &str) -> Result<Vec<u8>> {
    check_commit(commit)?;
    let mut bytes = format!("{PARSER} {commit}\n").into_bytes();
    for name in FILES {
        let mut article = Vec::new();
        platform::child_file(dir, &[], name)
            .with_context(|| format!("expected local OWASP file {name}"))?
            .take(MAX_PAGE as u64 + 1)
            .read_to_end(&mut article)?;
        ensure!(article.len() <= MAX_PAGE, "{name} exceeds 256 KiB");
        writeln!(bytes, "{} {name}", article.len())?;
        bytes.extend_from_slice(&article);
    }
    Ok(bytes)
}

fn header<'a>(rest: &mut &'a str) -> Result<(&'a str, &'a str)> {
    let (line, tail) = rest
        .split_once('\n')
        .context("missing Top 10 bundle header")?;
    *rest = tail;
    line.split_once(' ').context("invalid Top 10 bundle header")
}

#[derive(Serialize)]
pub(super) struct Details {
    commit: String,
    language: &'static str,
    mappings: usize,
    distinct_cwes: usize,
    files: BTreeMap<String, Value>,
}

pub(super) fn parse(bytes: &[u8]) -> Result<Catalog> {
    let mut rest = std::str::from_utf8(bytes).context("expected UTF-8 OWASP files")?;
    let (format, commit) = header(&mut rest)?;
    ensure!(format == PARSER, "expected an OWASP Top 10 bundle");
    check_commit(commit)?;
    let mut catalog = Catalog::empty("owasp.top10.en".into(), "2025".into(), LICENSE.into(), None)?;
    let mut files = BTreeMap::new();
    let mut targets = BTreeSet::new();
    let mut mappings = 0;
    for (index, name) in FILES.into_iter().enumerate() {
        let (size, file) = header(&mut rest)?;
        let len = size
            .parse::<usize>()
            .context("invalid Top 10 file length")?;
        ensure!(
            file == name && size == len.to_string() && (1..=MAX_PAGE).contains(&len),
            "expected bounded OWASP file {name}"
        );
        let (article, tail) = rest
            .split_at_checked(len)
            .context("truncated Top 10 file")?;
        rest = tail;
        let id = format!("A{:02}:2025", index + 1);
        let (title, links) =
            category(bytes, article, &id).with_context(|| format!("invalid OWASP file {name}"))?;
        mappings += links.len();
        targets.extend(links.iter().map(|link| link.target));
        let path = format!("2025/docs/en/{name}");
        let cite = citation(bytes, article.as_bytes(), &id);
        files.insert(
            id.clone(),
            json!({"path":path,"citation":cite,"mappings":links.len()}),
        );
        let row = json!({"id":id,"kind":"category","text":title,"path":path,"citation":cite,"links":links});
        catalog.records.insert(id, row);
    }
    ensure!(rest.is_empty(), "unexpected trailing Top 10 data");
    catalog.meta.count = catalog.records.len();
    catalog.top10 = Some(Details {
        commit: commit.into(),
        language: "en",
        mappings,
        distinct_cwes: targets.len(),
        files,
    });
    Ok(catalog)
}

// This reader recognizes the 2025 score table's first column, not arbitrary
// HTML. An otherwise valid list cut at a bullet boundary must fail closed.
fn score_count(body: &str) -> Result<usize> {
    let (_, table) = body
        .split_once("<table>")
        .context("missing OWASP score table")?;
    let (table, _) = table
        .split_once("</table>")
        .context("unfinished OWASP score table")?;
    fn cell(row: &str) -> Result<&str> {
        let row = row
            .trim()
            .strip_prefix("<tr>")
            .context("missing OWASP score row")?;
        let first = row
            .trim_start()
            .strip_prefix("<td>")
            .context("missing OWASP first cell")?;
        Ok(first
            .split_once("</td>")
            .context("unfinished OWASP first cell")?
            .0
            .trim())
    }
    let (labels, rows) = table
        .split_once("</tr>")
        .context("missing OWASP score headings")?;
    let (values, tail) = rows
        .split_once("</tr>")
        .context("missing OWASP score values")?;
    ensure!(
        cell(labels)? == "CWEs Mapped" && tail.trim().is_empty(),
        "unexpected OWASP score table"
    );
    let count = cell(values)?
        .parse::<usize>()
        .context("invalid mapped CWE count")?;
    ensure!((1..=256).contains(&count), "expected 1 to 256 mapped CWEs");
    Ok(count)
}

#[derive(Serialize)]
struct Link<'a> {
    relation: &'static str,
    target: &'a str,
    label: &'a str,
    citation: Value,
}

fn category<'a>(bytes: &[u8], article: &'a str, id: &str) -> Result<(&'a str, Vec<Link<'a>>)> {
    ensure!(!article.contains('\0'), "NUL in OWASP page");
    let (body, section) = article
        .split_once("\n## List of Mapped CWEs")
        .context("missing mapped CWEs heading")?;
    let (suffix, list) = section
        .split_once('\n')
        .context("missing mapped CWEs list")?;
    ensure!(suffix.trim().is_empty(), "unexpected mapped CWEs heading");
    let mut lines = body.lines();
    let heading = lines
        .next()
        .and_then(|s| s.strip_prefix("# "))
        .and_then(|s| s.trim_start().strip_prefix(id))
        .and_then(|s| s.strip_prefix(' '))
        .context("expected category heading for this file and year")?;
    let title = heading
        .split_once(" ![icon](")
        .map_or(heading, |(t, _)| t)
        .trim();
    ensure!(
        !title.is_empty() && title.len() <= 256 && !title.chars().any(char::is_control),
        "invalid OWASP category title"
    );
    // The English source uses bare, balanced backtick fences. Never turn
    // example text in an unfinished code block into a mapping section.
    let mut fenced = false;
    for line in lines.map(str::trim) {
        if line == "```" {
            fenced = !fenced;
        } else {
            ensure!(
                !line.starts_with("```") && !line.starts_with("~~~"),
                "unsupported OWASP code fence"
            );
        }
    }
    ensure!(!fenced, "unfinished OWASP code block");
    let expected = score_count(body)?;
    let mut seen = BTreeSet::new();
    let mut links = Vec::new();
    for line in list.lines().filter(|s| !s.trim().is_empty()) {
        ensure!(
            links.len() < expected,
            "more links than declared in OWASP score table"
        );
        let (target, label) = bullet(line)?;
        ensure!(seen.insert(target), "duplicate CWE in OWASP category");
        let cite = citation(bytes, line.as_bytes(), target);
        links.push(Link {
            relation: "maps_to_cwe",
            target,
            label,
            citation: cite,
        });
    }
    ensure!(
        links.len() == expected,
        "shorter list than declared in OWASP score table"
    );
    Ok((title, links))
}

fn bullet(line: &str) -> Result<(&str, &str)> {
    let (text, number) = line
        .trim_end()
        .strip_prefix("* [")
        .and_then(|s| s.strip_suffix(".html)"))
        .and_then(|s| s.split_once("](https://cwe.mitre.org/data/definitions/"))
        .context("expected an explicit MITRE CWE link")?;
    let (target, label) = text
        .split_once([' ', '\t'])
        .context("missing OWASP CWE label")?;
    let label = label.trim();
    ensure!(
        !label.is_empty()
            && label.len() <= 512
            && !label.contains(['[', ']'])
            && !label.chars().any(char::is_control)
            && target == cwe::identifier(number)?,
        "invalid CWE label or mismatched destination"
    );
    Ok((target, label))
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Lookup {
    /// OWASP Top 10 snapshot.
    snapshot_id: String,
    /// Local MITRE CWE XML snapshot. No implicit latest edition.
    #[arg(long, allow_hyphen_values = true)]
    cwe_snapshot_id: String,
    /// Exact edition-specific category ID, for example A01:2025.
    #[arg(long)]
    category: Option<String>,
    /// Exact CWE ID, for example CWE-22.
    #[arg(long)]
    cwe: Option<String>,
    /// Return only explicit links whose target is absent from this CWE edition.
    #[arg(long)]
    #[serde(default)]
    unresolved_only: bool,
    /// Repeat the same selection with next_after from the preceding page.
    #[arg(long)]
    after: Option<String>,
    #[arg(long)]
    #[schemars(range(min = 1, max = 100))]
    limit: Option<u32>,
}

impl Lookup {
    pub(super) fn validate(&self) -> Result<()> {
        store::validate_id(&self.snapshot_id)?;
        store::validate_id(&self.cwe_snapshot_id)?;
        if let Some(id) = &self.category {
            ensure!(
                (1..=10).any(|n| format!("A{n:02}:2025") == *id),
                "expected A01:2025 through A10:2025"
            );
        }
        if let Some(id) = &self.cwe {
            cwe::identifier(id.strip_prefix("CWE-").context("expected CWE identifier")?)?;
        }
        validate_page(self.after.as_deref(), self.limit)
    }

    pub(super) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let receipt = artifacts::record(client, owner, &self.snapshot_id)
            .await?
            .context("OWASP snapshot not found")?;
        ensure!(
            receipt["dataset_parser"] == PARSER,
            "expected OWASP Top 10 snapshot"
        );
        let top = super::inline(root, &receipt)?;
        let definitions = super::cwe_edition(root, client, owner, &self.cwe_snapshot_id).await?;
        self.resolve(&top, &definitions)
    }

    fn resolve(&self, top: &Edition, definitions: &Edition) -> Result<Value> {
        // Page by the pair, not the target. A CWE can occur in several categories.
        let mut pairs = BTreeMap::new();
        for (id, category) in &top.records {
            if self.category.as_ref().is_some_and(|c| c != id) {
                continue;
            }
            for link in category["links"]
                .as_array()
                .context("missing OWASP links")?
            {
                let target = link["target"].as_str().context("missing CWE ID")?;
                if self.cwe.as_ref().is_some_and(|q| q != target) {
                    continue;
                }
                let definition = definitions.records.get(target);
                if !self.unresolved_only || definition.is_none() {
                    pairs.insert(format!("{id}:{target}"), (category, link, definition));
                }
            }
        }
        let scope = json!([
            "lookup-top10",
            top.snapshot,
            definitions.snapshot,
            self.category,
            self.cwe,
            self.unresolved_only
        ]);
        let (records, next) = page(
            pairs.keys().map(String::as_str),
            |key| {
                let (row, link, definition) = pairs[key];
                let category = json!({"id":row["id"],"text":row["text"],"path":row["path"],"citation":row["citation"]});
                let status = if definition.is_some() {
                    "resolved"
                } else {
                    "unresolved"
                };
                Ok(Some(
                    json!({"category":category,"link":link,"definition":definition,"status":status}),
                ))
            },
            scope,
            self.after.as_deref(),
            self.limit,
        )?;
        let status = if records.is_empty() {
            "unknown"
        } else {
            "matched"
        };
        Ok(
            json!({"snapshot":top.snapshot,"cwe_snapshot":definitions.snapshot,"status":status,
            "records":records,"next_after":next}),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const BULLET: &str = "* [CWE-20\tDemo title](https://cwe.mitre.org/data/definitions/20.html)";
    const HEADING: &str = "## List of Mapped CWEs";

    fn sample() -> String {
        format!(
            "#  A01:2025 Café ![icon](example)\n<table><tr><td>CWEs Mapped </td></tr><tr><td>1</td></tr></table>\n```\n{BULLET}\n```\n{HEADING}\n{BULLET}\n"
        )
    }

    #[test]
    fn cite_only_the_mapping_list() -> Result<()> {
        for article in [
            sample(),
            sample().replace('\n', "\r\n"),
            sample().trim_end().into(),
        ] {
            let (title, links) = category(article.as_bytes(), &article, "A01:2025")?;
            assert_eq!(title, "Café");
            assert_eq!(links.len(), 1);
            assert_eq!(links[0].target, "CWE-20");
            assert_eq!(links[0].label, "Demo title");
            assert_eq!(
                links[0].citation,
                json!({"id":"CWE-20","offset":article.rfind(BULLET).unwrap(),
                "bytes":BULLET.len(),"sha256":store::sha256_hex(BULLET.as_bytes())})
            );
        }
        Ok(())
    }

    #[test]
    fn reject_ambiguous_or_incomplete_lists() {
        let src = sample();
        for bad in [
            src.replace("A01:2025", "A02:2025"),
            src.replace("A01:2025", "A01:2021"),
            src.replace(HEADING, "## References"),
            src.replace(HEADING, &format!("{HEADING}\n{HEADING}")),
            src.replace(HEADING, &format!("```\n{HEADING}")),
            src.replace("CWEs Mapped", "Other"),
            src.replace(">1<", ">2<"),
            src.replace(">1<", ">257<"),
            format!("{}{BULLET}", src.replace(">1<", ">2<")),
            src.replace("CWE-20", "CWE-020"),
            src.replace("20.html", "21.html"),
            src.replace("20.html", "20.html?param"),
            src.replace("mitre.org", "example.org"),
            src.replace("Demo title", "other](page) [CWE-20"),
            src.replace("Demo title", "Demo\rtitle"),
            src.replace("Demo title", ""),
        ] {
            assert!(category(bad.as_bytes(), &bad, "A01:2025").is_err(), "{bad}");
        }
    }

    #[test]
    fn validate_bundle_frames_and_commit() -> Result<()> {
        let commit = "a".repeat(40);
        let mut text = format!("{PARSER} {commit}\n");
        for (i, file) in FILES.iter().enumerate() {
            let doc = sample().replace("A01:", &format!("A{:02}:", i + 1));
            text.push_str(&format!("{} {file}\n{doc}", doc.len()));
        }
        let edition = parse(text.as_bytes())?;
        assert_eq!(edition.records.len(), 10);
        assert_eq!(edition.top10.unwrap().distinct_cwes, 1);
        for bad in [
            text.replace(&commit, &commit.to_uppercase()),
            text.replace(&commit, "abc"),
            text.replace(FILES[0], FILES[1]),
            text.replace(FILES[1], "../unknown.md"),
            text.replace(&format!("{} ", sample().len()), "0 "),
            text.replace(&format!("{} ", sample().len()), "262145 "),
            text[..text.len() - 1].to_string(),
            format!("{text}trailing"),
        ] {
            assert!(parse(bad.as_bytes()).is_err());
        }
        Ok(())
    }

    #[test]
    fn cwe_and_category_filters_are_exact() -> Result<()> {
        let mut q: Lookup = serde_json::from_value(
            json!({"snapshot_id":"top","cwe_snapshot_id":"xml","category":"A10:2025","cwe":"CWE-1"}),
        )?;
        q.validate()?;
        for value in ["A1:2025", "A01:2021", "A11:2025", "CWE-1"] {
            q.category = Some(value.into());
            assert!(q.validate().is_err());
        }
        q.category = None;
        for value in ["1", "CWE-01", "cwe-1", "CWE-", "CWE-1 "] {
            q.cwe = Some(value.into());
            assert!(q.validate().is_err());
        }
        Ok(())
    }
}
