use super::*;

const ID: &str = "x-example--f6f1ec30-c895-4a95-9891-a5711d4559af";
const CREATED: &str = "2026-01-01T00:00:00.123Z";
const MARK: &str = "marking-definition--90d348ae-f883-4746-96a6-1e90208607d9";

fn item() -> Value {
    json!({"type":"x-example","id":ID,"created":CREATED,"modified":CREATED,"spec_version":"2.1","name":"Example"})
}

fn bundle(objects: Value) -> Vec<u8> {
    serde_json::to_vec(&json!({"type":"bundle","id":"bundle--1ca3bf73-f485-45dd-a473-8b523a8189f2","objects":objects})).unwrap()
}

fn custom(objects: Value) -> Result<Catalog> {
    let meta = Catalog::empty("local".into(), "1".into(), "Internal".into(), None)?.meta;
    parse(&bundle(objects), Some(meta))
}

#[test]
fn attack_checks_exact_members_even_when_collection_is_last() -> Result<()> {
    let mut collection = json!({"id":"x-mitre-collection--90c00720-636b-4485-b342-8751d232bf09",
        "type":"x-mitre-collection","spec_version":"2.1","created":CREATED,"modified":CREATED,
        "x_mitre_version":"20.1","x_mitre_contents":[{"object_ref":ID,"object_modified":CREATED}]});
    let check = |c: &Value| parse(&bundle(json!([item(), c])), None);
    let catalog = check(&collection)?;
    assert_eq!(catalog.meta.namespace, "mitre.attack.ics");
    assert_eq!(catalog.meta.edition, "20.1");
    assert!(catalog.meta.license.contains("The MITRE Corporation"));
    assert_eq!(catalog.stix.unwrap().references, 1);
    let member = collection["x_mitre_contents"][0].clone();
    for contents in [
        json!([member, member]),
        json!([]),
        json!([{"object_ref":ID,"object_modified":"2026-01-01T00:00:00.123001Z"}]),
        json!([member,{"object_ref":collection["id"],"object_modified":CREATED}]),
        json!([member,{"object_ref":MARK,"object_modified":CREATED}]),
    ] {
        collection["x_mitre_contents"] = contents;
        assert!(check(&collection).is_err());
    }
    assert!(parse(&bundle(json!([item()])), None).is_err());
    Ok(())
}

#[test]
fn distinct_instants_revocation_and_history_are_order_independent() -> Result<()> {
    let mut second = item();
    second["created"] = json!("2026-01-01T00:00:00.123000Z");
    second["modified"] = json!("2026-01-01T00:00:00.1231Z");
    second["revoked"] = json!(true);
    let catalog = custom(json!([second, item()]))?;
    assert_eq!(catalog.records[ID]["revoked"], true);
    assert_eq!(
        catalog.records[ID]["previous_versions"][0]["modified"],
        CREATED
    );
    for modified in [
        "2026-01-01T00:00:00.123000Z",
        "2026-01-01T00:00:00.1231000000Z",
        "2025-01-01T00:00:00.000Z",
        "2026-02-30T00:00:00.123Z",
        "2026-01-01T00:00:01Z",
    ] {
        let mut other = item();
        other["modified"] = json!(modified);
        assert!(custom(json!([item(), other])).is_err());
    }
    let mut first = item();
    first["revoked"] = json!(true);
    assert!(custom(json!([first, second])).is_err());
    Ok(())
}

#[test]
fn selectors_and_nested_references_are_checked_against_original_data() -> Result<()> {
    let extension = "extension-definition--ea9eef2a-5c31-4894-836b-b7cd58f2bb3a";
    let mut example = item();
    example["extensions"] =
        json!({(extension):{"extension_type":"property-extension","rows":[{"x_parent_ref":ID}]}});
    example["granular_markings"] = json!([{"marking_ref":MARK,"selectors":[format!("extensions.{extension}.rows.[0].x_parent_ref")]}]);
    let catalog = custom(json!([example]))?;
    let details = catalog.stix.unwrap();
    assert_eq!((details.references, details.unresolved_references), (3, 2));
    let links = catalog.records[ID]["links"].as_array().unwrap();
    let parent = links.iter().find(|v| v["target"] == ID).unwrap();
    assert_eq!(parent["target_present"], true);
    assert_eq!(
        example.pointer(parent["path"].as_str().unwrap()).unwrap(),
        ID
    );
    for selector in ["missing", "extensions.[0]", "name.[0]", "name."] {
        example["granular_markings"][0]["selectors"] = json!([selector]);
        assert!(custom(json!([example])).is_err());
    }
    let mark = json!({"type":"marking-definition","spec_version":"2.1","created":CREATED,
        "id":MARK,"definition_type":"statement","definition":{"statement":"Internal"},"object_marking_refs":[MARK]});
    assert!(custom(json!([mark])).is_err());
    Ok(())
}

#[test]
fn malformed_bundles_and_ambiguous_references_fail_closed() -> Result<()> {
    let mut example = item();
    for (name, value) in [
        ("object_marking_refs", json!([ID])),
        ("created_by_ref", json!(MARK)),
        ("type", json!("relationship")),
        ("revoked", json!("false")),
        ("x_bad_refs", json!([1])),
        ("x_bad_ref", json!("invalid")),
        ("description", json!("d".repeat(65536))),
    ] {
        example[name] = value;
        assert!(custom(json!([example])).is_err());
        example = item();
    }
    assert!(custom(json!([])).is_err());
    let id = "relationship--00e24746-5ef3-4b7f-8cca-0b205c246c8c";
    let relation = json!({"type":"relationship","id":id,"spec_version":"2.1","source_ref":ID,
        "target_ref":MARK,"relationship_type":"related-to","created":CREATED,"modified":CREATED});
    assert!(custom(json!([relation])).is_err());
    let mut observable =
        json!({"type":"file","id":"file--fc1a78a1-6942-521b-b15e-50da49583d02","name":"report"});
    assert!(custom(json!([observable])).is_ok());
    observable["modified"] = json!(CREATED);
    assert!(custom(json!([observable])).is_err());
    Ok(())
}

#[test]
fn envelope_and_offsets_ignore_json_delimiters_in_strings() -> Result<()> {
    let mut example = item();
    example["name"] = json!("Δ [ ], } \" \\ {");
    let raw = serde_json::to_string(&example)?;
    let envelope = format!(
        r#"{{"objects": [  {raw}  ], "id":"bundle--1ca3bf73-f485-45dd-a473-8b523a8189f2", "type":"bundle"}}"#
    );
    let check = |s: &str| {
        let meta = Catalog::empty("test".into(), "1".into(), "Internal".into(), None)?.meta;
        parse(s.as_bytes(), Some(meta))
    };
    let catalog = check(&envelope)?;
    let citation = &catalog.records[ID]["citation"];
    assert_eq!(citation["offset"], envelope.find(&raw).unwrap());
    assert_eq!(citation["bytes"], raw.len());
    for malformed in [
        envelope.replace("  ]", ", ]"),
        envelope.replace("  ]", &format!(" {raw}]")),
        envelope.replace("\"objects\"", r#""objects":[],"objects""#),
        envelope.replace(&raw, ""),
        format!("{envelope} null"),
    ] {
        assert!(check(&malformed).is_err());
    }
    Ok(())
}
