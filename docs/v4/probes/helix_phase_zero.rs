//! Disposable capability probe for HelixDB v3.7.0; not Tinybrain implementation.
//! Run with HELIX_TELEMETRY_LEVEL=off and DO_NOT_TRACK=1 in a network-denied sandbox.
use helix_db::dsl::prelude::*;
use helix_db::{Client, HelixDbSource};
use serde_json::{Value, json};
use std::{collections::BTreeMap, num::NonZeroUsize, time::Duration};

async fn query(client: &Client, req: QueryRequest) -> Value {
    client.query(req).send().await.expect("real embedded query")
}

async fn await_index(client: &Client, receipt: Value) {
    assert_eq!(receipt["operation"]["kind"], "accepted", "{receipt}");
    let id = receipt["operation"]["operation_id"].as_str().unwrap();
    for _ in 0..200 {
        let status = query(
            client,
            QueryRequest::read(
                read_batch()
                    .var_as("operation", g().get_index_operation(id))
                    .returning(["operation"]),
            ),
        )
        .await;
        if status["operation"]["status"] == "succeeded" {
            return;
        }
        assert!(status["operation"]["status"] != "failed", "{status}");
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    panic!("index did not become ready");
}

#[tokio::main]
async fn main() {
    assert_eq!(std::env::var("HELIX_TELEMETRY_LEVEL").as_deref(), Ok("off"));
    let args: Vec<_> = std::env::args().collect();
    assert_eq!(
        args.len(),
        3,
        "usage: helix_phase_zero <create|crash|verify> <directory>"
    );
    let source = HelixDbSource::Disk {
        root: args[2].clone().into(),
        database: "phase-zero".into(),
    };
    let client = Client::open(source.clone())
        .await
        .expect("open real disk database");
    if args[1] == "create" || args[1] == "crash" {
        let created = query(
            &client,
            QueryRequest::write(
                write_batch()
                    .var_as(
                        "a",
                        g().add_n(
                            "Observation",
                            vec![
                                ("key", PropertyValue::from("obs-a")),
                                ("body", PropertyValue::from("alpha original evidence")),
                                ("embedding", PropertyValue::from(vec![1.0f32, 0.0, 0.0])),
                            ],
                        ),
                    )
                    .var_as(
                        "distractor",
                        g().add_n(
                            "Observation",
                            vec![
                                ("key", PropertyValue::from("obs-b")),
                                ("body", PropertyValue::from("beta contrasting evidence")),
                                ("embedding", PropertyValue::from(vec![0.0f32, 1.0, 0.0])),
                            ],
                        ),
                    )
                    .var_as("b", g().add_n("Artifact", vec![("key", "artifact-b")]))
                    .var_as(
                        "edge",
                        g().n(NodeRef::var("a"))
                            .add_e(
                                "DERIVED_FROM",
                                NodeRef::var("b"),
                                vec![("method", "fixture")],
                            )
                            .count(),
                    )
                    .returning(["edge"]),
            ),
        )
        .await;
        assert_eq!(created, json!({"edge": 1}));
        let equality = query(
            &client,
            QueryRequest::write(
                write_batch()
                    .var_as(
                        "operation",
                        g().create_index_if_not_exists(IndexSpec::node_equality(
                            "Observation",
                            "key",
                        )),
                    )
                    .returning(["operation"]),
            ),
        )
        .await;
        await_index(&client, equality).await;
        let text = query(
            &client,
            QueryRequest::write(
                write_batch()
                    .var_as(
                        "operation",
                        g().create_text_index_nodes("Observation", "body", None::<String>),
                    )
                    .returning(["operation"]),
            ),
        )
        .await;
        await_index(&client, text).await;
        let vector = query(
            &client,
            QueryRequest::write(
                write_batch()
                    .var_as(
                        "operation",
                        g().create_vector_index_nodes(
                            "Observation",
                            "embedding",
                            NonZeroUsize::new(3).unwrap(),
                            VectorDistanceMetric::Cosine,
                            None::<&str>,
                        ),
                    )
                    .returning(["operation"]),
            ),
        )
        .await;
        await_index(&client, vector).await;
    } else {
        assert_eq!(args[1], "verify");
    }
    let graph = client
        .cypher(
            "MATCH (n:Observation)-[:DERIVED_FROM]->(a:Artifact) RETURN n.body, a.key",
            BTreeMap::new(),
            None,
        )
        .await
        .unwrap();
    assert_eq!(
        graph.rows,
        vec![vec![json!("alpha original evidence"), json!("artifact-b")]]
    );
    let filtered = query(
        &client,
        QueryRequest::read(
            read_batch()
                .var_as(
                    "hits",
                    g().n_with_label_where("Observation", SourcePredicate::eq("key", "obs-a"))
                        .count(),
                )
                .returning(["hits"]),
        ),
    )
    .await;
    assert_eq!(filtered, json!({"hits": 1}));
    let text = query(
        &client,
        QueryRequest::read(
            read_batch()
                .var_as(
                    "hits",
                    g().text_search_nodes("Observation", "body", "alpha", 5, None)
                        .values(vec!["key"]),
                )
                .returning(["hits"]),
        ),
    )
    .await;
    assert_eq!(text, json!({"hits": [{"key": "obs-a"}]}));
    let missing = query(
        &client,
        QueryRequest::read(
            read_batch()
                .var_as(
                    "hits",
                    g().text_search_nodes("Observation", "body", "nonexistent", 5, None)
                        .values(vec!["key"]),
                )
                .returning(["hits"]),
        ),
    )
    .await;
    assert_eq!(missing, json!({"hits": []}));
    let vector = query(
        &client,
        QueryRequest::read(
            read_batch()
                .var_as(
                    "hits",
                    g().vector_search_nodes(
                        "Observation",
                        "embedding",
                        vec![1.0f32, 0.0, 0.0],
                        1,
                        None,
                    )
                    .values(vec!["key"]),
                )
                .returning(["hits"]),
        ),
    )
    .await;
    assert_eq!(vector, json!({"hits": [{"key": "obs-a"}]}));
    let contrasting = query(
        &client,
        QueryRequest::read(
            read_batch()
                .var_as(
                    "hits",
                    g().vector_search_nodes(
                        "Observation",
                        "embedding",
                        vec![0.0f32, 1.0, 0.0],
                        1,
                        None,
                    )
                    .values(vec!["key"]),
                )
                .returning(["hits"]),
        ),
    )
    .await;
    assert_eq!(contrasting, json!({"hits": [{"key": "obs-b"}]}));
    let invalid = QueryRequest::write(
        write_batch()
            .var_as(
                "changed",
                g().e_with_label("DERIVED_FROM")
                    .set_property("method", "changed"),
            )
            .var_as(
                "invalid",
                g().e_with_label("DERIVED_FROM")
                    .set_property("$label", "INVALID"),
            )
            .returning(Vec::<String>::new()),
    );
    let error = client
        .query::<Value>(invalid)
        .send()
        .await
        .expect_err("invalid batch must fail");
    assert!(
        error.to_string().contains("edge `$label` mutations"),
        "{error}"
    );
    let unchanged = query(
        &client,
        QueryRequest::read(
            read_batch()
                .var_as(
                    "edge",
                    g().e_with_label("DERIVED_FROM").values(vec!["method"]),
                )
                .returning(["edge"]),
        ),
    )
    .await;
    assert_eq!(unchanged, json!({"edge": [{"method": "fixture"}]}));
    if args[1] == "crash" {
        eprintln!("assertions passed; exiting 17 without Client::close or destructors");
        std::process::exit(17);
    }
    client.close().await.expect("flush and close");
    let reader = Client::open_reader(source).await.expect("read-only handle");
    let denied = reader
        .query::<Value>(QueryRequest::write(
            write_batch()
                .var_as("bad", g().add_n("Forbidden", vec![("key", "forbidden")]))
                .returning(["bad"]),
        ))
        .send()
        .await;
    assert!(denied.is_err(), "read-only writer unexpectedly succeeded");
    let absent = query(
        &reader,
        QueryRequest::read(
            read_batch()
                .var_as("count", g().n_with_label("Forbidden").count())
                .returning(["count"]),
        ),
    )
    .await;
    assert_eq!(absent, json!({"count": 0}));
    reader.close().await.expect("reader closes");
    println!(
        "{{\"mode\":\"{}\",\"disk_graph\":true,\"filter\":true,\"text\":true,\"vector\":true,\"rollback\":true,\"read_only\":true}}",
        args[1]
    );
}
