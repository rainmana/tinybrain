//! Only explicit properties and ID references are projected. The original
//! object, including extensions and non-indexed fields, stays in the snapshot.
use super::{identifier, name, required, timestamp};
use anyhow::{Context, Result, ensure};
use serde_json::{Value, json};
use time::OffsetDateTime;

fn list(value: &Value) -> Result<&[Value]> {
    value
        .as_array()
        .filter(|v| !v.is_empty() && v.len() <= 256)
        .map(Vec::as_slice)
        .context("expected 1 to 256 STIX values")
}

fn reference(target: &Value, field: &str, path: &str, links: &mut Vec<Value>) -> Result<()> {
    ensure!(
        links.len() < 256 && path.len() <= 512,
        "too many or oversized STIX links"
    );
    let id = target.as_str().context("invalid STIX reference")?;
    let kind = identifier(id)?;
    ensure!(
        kind != "bundle"
            && (field != "created_by_ref" || kind == "identity")
            && (!matches!(field, "object_marking_refs" | "marking_ref")
                || kind == "marking-definition"),
        "invalid STIX reference type"
    );
    links.push(json!({"relation":field,"target":id,"path":path}));
    Ok(())
}

fn references(
    value: &Value,
    path: &mut String,
    links: &mut Vec<Value>,
    collection: bool,
) -> Result<()> {
    use std::fmt::Write as _;
    let at = path.len();
    match value {
        Value::Object(fields) => {
            for (field, v) in fields {
                // Collection members are checked against their exact versions
                // as a group instead of returning thousands of links per row.
                if collection && field == "x_mitre_contents" {
                    continue;
                }
                if at == 0
                    && value["type"] == "relationship"
                    && matches!(field.as_str(), "source_ref" | "target_ref")
                {
                    continue;
                }
                if !v.is_array()
                    && !v.is_object()
                    && !field.ends_with("_ref")
                    && !field.ends_with("_refs")
                {
                    continue;
                }
                ensure!(field.len() <= 512, "oversized STIX field");
                path.push('/');
                path.push_str(&field.replace('~', "~0").replace('/', "~1"));
                if field.ends_with("_ref") {
                    reference(v, field, path, links)?;
                } else if field.ends_with("_refs") {
                    for (n, id) in list(v)?.iter().enumerate() {
                        reference(id, field, &format!("{path}/{n}"), links)?;
                    }
                } else {
                    if path.starts_with("/extensions/")
                        && field.starts_with("extension-definition--")
                    {
                        reference(&json!(field), "extension-definition", path, links)?;
                    }
                    references(v, path, links, false)?;
                }
                path.truncate(at);
            }
        }
        Value::Array(entries) => {
            for (n, v) in entries.iter().enumerate() {
                write!(path, "/{n}")?;
                references(v, path, links, false)?;
                path.truncate(at);
            }
        }
        _ => {}
    }
    Ok(())
}

// Selectors refer to original STIX properties, not the projected search row.
fn selected(mut object: &Value, selector: &str) -> bool {
    if selector.len() > 512 {
        return false;
    }
    for part in selector.split('.') {
        let next = match object {
            Value::Object(fields) if !part.is_empty() => fields.get(part),
            Value::Array(items) => part
                .strip_prefix('[')
                .and_then(|p| p.strip_suffix(']'))
                .filter(|s| s.bytes().all(|b| b.is_ascii_digit()))
                .and_then(|s| s.parse::<usize>().ok())
                .and_then(|n| items.get(n)),
            _ => None,
        };
        let Some(next) = next else {
            return false;
        };
        object = next;
    }
    true
}

fn markings(object: &Value, row: &mut Value) -> Result<()> {
    if let Some(marks) = object.get("object_marking_refs") {
        list(marks)?;
        row["object_marking_refs"] = marks.clone();
    }
    if let Some(marks) = object.get("granular_markings") {
        for mark in list(marks)? {
            let lang = mark.get("lang");
            ensure!(
                lang.is_some() != mark.get("marking_ref").is_some()
                    && lang.is_none_or(|s| s.as_str().is_some_and(|l| !l.trim().is_empty()))
                    && list(&mark["selectors"])?
                        .iter()
                        .all(|s| s.as_str().is_some_and(|v| selected(object, v))),
                "invalid STIX granular marking"
            );
        }
        row["granular_markings"] = marks.clone();
    }
    if object["type"] == "marking-definition" {
        ensure!(
            !object["object_marking_refs"]
                .as_array()
                .is_some_and(|ms| ms.contains(&object["id"]))
                && !object["granular_markings"]
                    .as_array()
                    .is_some_and(|ms| ms.iter().any(|m| m["marking_ref"] == object["id"])),
            "marking definition cannot mark itself"
        );
        if object.get("definition").is_some() || object.get("definition_type").is_some() {
            let kind = required(object, "definition_type")?;
            ensure!(
                object["definition"].is_object(),
                "invalid STIX marking definition"
            );
            if matches!(kind, "statement" | "tlp") {
                required(&object["definition"], kind)?;
            }
            row["definition_type"] = json!(kind);
            row["definition"] = object["definition"].clone();
        } else {
            ensure!(
                object["extensions"]
                    .as_object()
                    .is_some_and(|v| !v.is_empty()),
                "missing STIX marking definition"
            );
        }
    }
    Ok(())
}

fn dates(object: &Value, kind: &str, row: &mut Value) -> Result<Option<OffsetDateTime>> {
    let created = object.get("created").map(timestamp).transpose()?;
    let modified = object.get("modified").map(timestamp).transpose()?;
    let observable = matches!(
        kind,
        "artifact"
            | "autonomous-system"
            | "directory"
            | "domain-name"
            | "email-addr"
            | "email-message"
            | "file"
            | "ipv4-addr"
            | "ipv6-addr"
            | "mac-addr"
            | "mutex"
            | "network-traffic"
            | "process"
            | "software"
            | "url"
            | "user-account"
            | "windows-registry-key"
            | "x509-certificate"
    );
    ensure!(
        object["spec_version"] == "2.1" || (observable && object.get("spec_version").is_none()),
        "expected STIX 2.1"
    );
    if observable {
        ensure!(
            created.is_none()
                && modified.is_none()
                && object.get("revoked").is_none()
                && object.get("created_by_ref").is_none(),
            "version properties on a STIX cyber-observable"
        );
    } else {
        match (created, modified) {
            (Some(_), None) if kind == "marking-definition" => {}
            (Some(start), Some(end)) if kind != "marking-definition" && start <= end => {}
            (None, None) if kind.starts_with("x-") => {}
            _ => anyhow::bail!("invalid STIX creation or modification time"),
        }
    }
    for field in ["created", "modified"] {
        if let Some(v) = object.get(field) {
            row[field] = v.clone();
        }
    }
    Ok(modified)
}

fn endpoint(id: &str) -> Result<bool> {
    Ok(!matches!(
        identifier(id)?,
        "bundle" | "relationship" | "sighting" | "marking-definition" | "language-content"
    ))
}

pub(super) fn project(object: &Value, collection: bool) -> Result<(Option<OffsetDateTime>, Value)> {
    let kind = required(object, "type")?;
    let id = required(object, "id")?;
    ensure!(
        kind != "bundle" && identifier(id)? == kind,
        "expected a STIX 2.1 object with a matching ID"
    );
    let mut row = json!({"kind":kind,"id":id,"spec_version":"2.1"});
    let version = dates(object, kind, &mut row)?;
    let mut text = Vec::new();
    for field in [
        "name",
        "description",
        "x_mitre_shortname",
        "x_mitre_version",
    ] {
        if object.get(field).is_some() {
            let value = required(object, field)?;
            row[field] = json!(value);
            if field != "x_mitre_version" {
                text.push(value);
            }
        }
    }
    if let Some(refs) = object.get("external_references") {
        let mut external = Vec::new();
        for r in list(refs)? {
            let mut entry = json!({"source_name":required(r,"source_name")?});
            if r.get("external_id").is_some() {
                let external_id = required(r, "external_id")?;
                ensure!(external_id.len() <= 256, "oversized external STIX ID");
                entry["external_id"] = json!(external_id);
                text.push(external_id);
            }
            external.push(entry);
        }
        row["external_references"] = Value::Array(external);
    }
    for flag in ["revoked", "x_mitre_deprecated", "x_mitre_is_subtechnique"] {
        if let Some(value) = object.get(flag) {
            ensure!(value.is_boolean(), "invalid STIX state flag");
            row[flag] = value.clone();
        } else if flag != "x_mitre_is_subtechnique" {
            row[flag] = json!(false);
        }
    }
    ensure!(
        version.is_some() || row["revoked"] == false,
        "revocation requires a STIX version"
    );
    if let Some(phases) = object.get("kill_chain_phases") {
        for phase in list(phases)? {
            required(phase, "kill_chain_name")?;
            required(phase, "phase_name")?;
        }
        row["kill_chain_phases"] = phases.clone();
    }
    if let Some(extensions) = object.get("extensions") {
        let entries = extensions.as_object().context("invalid STIX extensions")?;
        ensure!(
            !entries.is_empty() && entries.values().all(Value::is_object),
            "expected STIX extension objects"
        );
        row["extension_ids"] = json!(entries.keys().collect::<Vec<_>>());
    }
    markings(object, &mut row)?;
    let mut links = Vec::new();
    if kind == "relationship" {
        let relation = required(object, "relationship_type")?;
        let source = required(object, "source_ref")?;
        let target = required(object, "target_ref")?;
        ensure!(
            name(relation) && endpoint(source)? && endpoint(target)?,
            "invalid STIX relationship"
        );
        links.push(json!({"relation":relation,"source":source,"target":target}));
        row["relationship_type"] = json!(relation);
        row["source_ref"] = json!(source);
        row["target_ref"] = json!(target);
        text.push(relation);
    }
    references(object, &mut String::new(), &mut links, collection)?;
    row["links"] = Value::Array(links);
    row["text"] = json!(text.join("\n"));
    Ok((version, row))
}
