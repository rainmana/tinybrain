//! A fixed field vocabulary with no expression language. Values are inserted
//! once, never reparsed as template text or evaluated by another program.
use anyhow::{Context, Result, ensure};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

const MAX_TEXT: usize = 128 * 1024;

#[derive(Deserialize, Serialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub(super) struct Definition {
    format: String,
    pub(super) name: String,
    sections: Vec<Section>,
}

#[derive(Deserialize, Serialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
struct Section {
    heading: String,
    scope: Scope,
    text: String,
}

#[derive(Clone, Copy, Deserialize, Serialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
enum Scope {
    Report,
    Event,
    Comparison,
    Original,
}

impl Scope {
    fn fields(self) -> &'static [&'static str] {
        match self {
            Self::Report => &[
                "title",
                "report_id",
                "author",
                "role",
                "as_of",
                "event_count",
                "original_count",
                "pair_count",
                "observed",
                "reported",
                "inferred",
            ],
            Self::Event => &[
                "event_id",
                "revision",
                "sequence",
                "author",
                "role",
                "note",
                "basis",
                "at",
                "end",
                "evidence_id",
                "evidence_sha256",
            ],
            Self::Comparison => &["left", "right", "relation"],
            Self::Original => &[
                "artifact_id",
                "bytes",
                "sha256",
                "source",
                "acquired_unix_ms",
            ],
        }
    }
}

fn unsafe_text(c: char) -> bool {
    c.is_control()
        || matches!(c,'\u{2028}'..='\u{202e}' | '\u{2066}'..='\u{2069}' | '\u{061c}' | '\u{200e}' | '\u{200f}')
}

fn label(text: &str) -> Result<()> {
    ensure!(
        !text.trim().is_empty()
            && text.len() <= 128
            && !text.contains(['{', '}'])
            && !text.chars().any(unsafe_text),
        "invalid template name or heading"
    );
    Ok(())
}

enum Part<'a> {
    Literal(&'a str),
    Field(&'a str),
}

impl Section {
    fn parts(&self) -> Result<Vec<Part<'_>>> {
        label(&self.heading)?;
        ensure!(
            !self.text.trim().is_empty() && !self.text.chars().any(|c| c != '\n' && unsafe_text(c)),
            "invalid template text"
        );
        let mut parts = Vec::new();
        let mut rest = self.text.as_str();
        while let Some(index) = rest.find(['{', '}']) {
            parts.push(Part::Literal(&rest[..index]));
            let (name, tail) = rest[index..]
                .strip_prefix("{{")
                .and_then(|s| s.split_once("}}"))
                .context("malformed template placeholder")?;
            ensure!(
                self.scope.fields().contains(&name),
                "unknown template placeholder for section scope"
            );
            parts.push(Part::Field(name));
            rest = tail;
        }
        parts.push(Part::Literal(rest));
        Ok(parts)
    }
}

fn push(out: &mut String, s: &str) -> Result<()> {
    ensure!(
        out.len() + s.len() <= MAX_TEXT,
        "rendered report exceeds 128 KiB"
    );
    out.push_str(s);
    Ok(())
}

fn line(out: &mut String, parts: &[Part], row: &Value) -> Result<()> {
    for part in parts {
        match part {
            Part::Literal(s) => push(out, s)?,
            Part::Field(name) => {
                match &row[*name] {
                    Value::String(s) => {
                        // Prevent embedded newlines and terminal controls from
                        // turning a single input value into extra rows.
                        let mut start = 0;
                        for (i, c) in s.char_indices().filter(|(_, c)| unsafe_text(*c)) {
                            push(out, &s[start..i])?;
                            push(out, &c.escape_default().to_string())?;
                            start = i + c.len_utf8();
                        }
                        push(out, &s[start..])?;
                    }
                    Value::Number(n) => push(out, &n.to_string())?,
                    _ => anyhow::bail!("unresolved template placeholder"),
                }
            }
        }
    }
    push(out, "\n")
}

impl Definition {
    pub(super) fn validate(&self) -> Result<()> {
        ensure!(
            self.format == "tinybrain.timeline.template.v1",
            "unsupported template format"
        );
        label(&self.name)?;
        ensure!(
            (1..=12).contains(&self.sections.len()),
            "template requires 1 to 12 sections"
        );
        for section in &self.sections {
            section.parts()?;
        }
        Ok(())
    }

    pub(super) fn render(
        &self,
        selection: &Value,
        inputs: &Value,
        analysis: &Value,
    ) -> Result<String> {
        let events = inputs["events"].as_array().context("missing events")?;
        let originals = inputs["originals"]
            .as_array()
            .context("missing originals")?;
        let comparisons = analysis["comparisons"]
            .as_array()
            .context("missing comparisons")?;
        let mut summary = selection.clone();
        summary["event_count"] = json!(events.len());
        summary["original_count"] = json!(originals.len());
        summary["pair_count"] = json!(comparisons.len());
        for field in ["observed", "reported", "inferred"] {
            summary[field] = analysis["basis_counts"][field].clone();
        }
        let mut out = String::new();
        for section in &self.sections {
            let parts = section.parts()?;
            if !out.is_empty() {
                push(&mut out, "\n")?;
            }
            push(&mut out, &section.heading)?;
            push(&mut out, "\n")?;
            match section.scope {
                Scope::Report => line(&mut out, &parts, &summary)?,
                Scope::Event => {
                    for event in events {
                        let mut row = event.clone();
                        let time = &event["occurrence"];
                        row["basis"] = time["basis"].clone();
                        row["at"] = time["at"].clone();
                        row["end"] = if time["end"].is_null() {
                            json!("point")
                        } else {
                            time["end"].clone()
                        };
                        line(&mut out, &parts, &row)?;
                    }
                }
                Scope::Comparison => {
                    for pair in comparisons {
                        line(&mut out, &parts, pair)?;
                    }
                }
                Scope::Original => {
                    for original in originals {
                        line(&mut out, &parts, original)?;
                    }
                }
            }
        }
        Ok(out)
    }
}
