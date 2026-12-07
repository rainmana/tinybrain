//! Helix nodes owned by a single imported session.
use super::sessions;
use crate::store;
use anyhow::Result;
use helix_db::{Client, dsl::prelude::*};
use serde_json::Value;

#[derive(Clone, Copy)]
pub(super) struct SessionChildren {
    pub(super) label: &'static str,
    pub(super) edge: &'static str,
    pub(super) properties: &'static [&'static str],
}

impl SessionChildren {
    pub(super) fn add(
        &self,
        write: WriteBatch,
        i: usize,
        session: &str,
        props: Vec<(&str, &str)>,
    ) -> WriteBatch {
        let parent = format!("s{i}");
        let node = format!("n{i}");
        write
            .var_as(&parent, sessions::session_node(session))
            .var_as(&node, g().add_n(self.label, props))
            .var_as(
                &format!("edge{i}"),
                g().n(NodeRef::var(&parent))
                    .add_e(self.edge, NodeRef::var(&node), Vec::<(&str, &str)>::new())
                    .count(),
            )
    }

    pub(super) async fn fetch<'a>(
        &self,
        client: &Client,
        ids: impl Iterator<Item = &'a str>,
    ) -> Result<Value> {
        let mut read = read_batch();
        let mut returns = Vec::new();
        for (i, id) in ids.enumerate() {
            let node = format!("n{i}");
            let parent = format!("s{i}");
            let fields = format!("d{i}");
            let owner = format!("o{i}");
            let header = format!("h{i}");
            read = read
                .var_as(
                    &node,
                    g().n_with_label_where(
                        self.label,
                        SourcePredicate::eq("key", store::sha256_hex(id.as_bytes())),
                    ),
                )
                .var_as(
                    &fields,
                    g().n(NodeRef::var(&node)).values(self.properties.to_vec()),
                )
                .var_as(
                    &parent,
                    g().n(NodeRef::var(&node))
                        .in_(Some(self.edge))
                        .has_label("Session"),
                )
                .var_as(&owner, g().n(NodeRef::var(&parent)).values(vec!["key"]))
                .var_as(
                    &header,
                    g().n(NodeRef::var(&parent))
                        .in_(Some("HAS_SESSION"))
                        .has_label("TinybrainEngagement")
                        .values(vec!["id", "session_import_v1"]),
                );
            returns.extend([fields, owner, header]);
        }
        Ok(client
            .query(QueryRequest::read(read.returning(returns)))
            .send()
            .await?)
    }
}
