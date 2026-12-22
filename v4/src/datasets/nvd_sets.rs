//! Append-only NVD coverage. Select an annual baseline and a sequence of
//! overlapping modified feeds in a single engagement-owned Helix transaction.
mod lookup;
mod preview;
mod reconcile;
pub(crate) use lookup::Lookup;
pub(crate) use preview::Preview;

use super::feed;
use crate::{artifacts, kev, migration::files::is_digest, store};
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{collections::BTreeMap, path::Path};
use time::{Duration, OffsetDateTime, format_description::well_known::Rfc3339};

const LABEL: &str = "NvdSetV1";
const EDGE: &str = "HAS_NVD_SET";
const MAX_ANNUAL: usize = 64;
const MAX_WINDOWS: usize = 32;
// This also bounds rebase memory independently of the size of each edition.
const MAX_CHANGES: usize = 1_000_000;
const WINDOW: Duration = Duration::days(8);

fn cve_year(cve: &str) -> Result<u16> {
    ensure!(kev::catalog::valid_cve(cve), "expected a CVE identifier");
    // The first NVD shard also contains every earlier CVE ID.
    Ok(cve[4..8].parse::<u16>()?.max(2002))
}

fn instant(text: &str) -> Result<OffsetDateTime> {
    ensure!(
        text.len() <= 64 && matches!(text.as_bytes().get(10), Some(b'T' | b't')),
        "invalid NVD META time"
    );
    OffsetDateTime::parse(text, &Rfc3339).context("expected an offset-aware NVD META time")
}

#[derive(Serialize, Deserialize, PartialEq, Clone)]
#[serde(deny_unknown_fields)]
struct Member {
    year: Option<u16>,
    snapshot_id: String,
    sha256: String,
    bytes: u64,
    count: usize,
    edition: String,
    last_modified: Option<String>,
}

impl Member {
    fn from_snapshot(
        snapshot: &Value,
        year: Option<u16>,
        last_modified: Option<String>,
    ) -> Result<Self> {
        Ok(Self {
            year,
            snapshot_id: snapshot["snapshot_id"]
                .as_str()
                .context("missing snapshot ID")?
                .into(),
            sha256: snapshot["sha256"]
                .as_str()
                .context("missing digest")?
                .into(),
            bytes: snapshot["bytes"].as_u64().context("missing byte count")?,
            count: snapshot["count"]
                .as_u64()
                .context("missing record count")?
                .try_into()?,
            edition: snapshot["edition"]
                .as_str()
                .context("missing edition")?
                .into(),
            last_modified,
        })
    }

    fn time(&self) -> Result<Option<OffsetDateTime>> {
        self.last_modified.as_deref().map(instant).transpose()
    }
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Manifest {
    engagement_id: String,
    revision: u32,
    previous_set_id: Option<String>,
    pinned_unix_ms: i64,
    request_sha256: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    unreconciled: Option<reconcile::Unreconciled>,
    annual: Vec<Member>,
    modified: Vec<Member>,
}

impl Manifest {
    fn status(&self, id: &str) -> Result<Value> {
        let mut data = serde_json::to_value(self)?;
        data["set_id"] = json!(id);
        // Time between the initial annual editions and first rolling file
        // cannot establish completeness. Annual files can be months apart.
        data["initial_window_overlap_verified"] = json!(false);
        let deadline = self
            .modified
            .last()
            .map(Member::time)
            .transpose()?
            .flatten()
            .map(|d| d.unix_timestamp() + WINDOW.whole_seconds());
        data["next_window_before_unix"] = json!(deadline);
        Ok(data)
    }
}

async fn resolve(
    client: &Client,
    owner: &str,
    set_id: Option<&str>,
) -> Result<Option<(String, Manifest)>> {
    let mut nodes = g()
        .n_with_label_where("TinybrainEngagement", SourcePredicate::eq("id", owner))
        .out(Some(EDGE))
        .has_label(LABEL);
    if let Some(id) = set_id {
        nodes = nodes.has("set_id", id);
    }
    let read = read_batch()
        .var_as(
            "sets",
            nodes
                .order_by("revision", Order::Desc)
                .limit(2)
                .values(vec!["revision", "set_id", "manifest"]),
        )
        .returning(["sets"]);
    let result: Value = client.query(QueryRequest::read(read)).send().await?;
    let rows = result["sets"].as_array().context("invalid NVD set query")?;
    let Some(row) = rows.first() else {
        ensure!(set_id.is_none(), "NVD set not found");
        return Ok(None);
    };
    if let Some(other) = rows.get(1) {
        ensure!(
            set_id.is_none() && row["revision"] != other["revision"],
            "ambiguous NVD set"
        );
    }
    let text = row["manifest"].as_str().context("missing NVD manifest")?;
    let id = store::sha256_hex(text.as_bytes());
    ensure!(
        row["set_id"] == id && set_id.is_none_or(|requested| requested == id),
        "NVD manifest digest mismatch"
    );
    let data: Manifest = serde_json::from_str(text)?;
    ensure!(
        data.engagement_id == owner
            && data.revision > 0
            && row["revision"] == data.revision
            && (1..=MAX_ANNUAL).contains(&data.annual.len())
            && data.modified.len() <= MAX_WINDOWS,
        "invalid NVD set identity or coverage"
    );
    Ok(Some((id, data)))
}

#[derive(clap::Args, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub(crate) struct Status {
    /// SHA-256 of an earlier pinned set. Defaults to the latest revision.
    #[arg(long)]
    set_id: Option<String>,
}

impl Status {
    pub(super) fn validate(&self) -> Result<()> {
        ensure!(
            self.set_id.as_deref().is_none_or(is_digest),
            "expected a lowercase NVD set SHA-256"
        );
        Ok(())
    }

    pub(super) async fn apply(self, client: &Client, owner: &str) -> Result<Value> {
        match resolve(client, owner, self.set_id.as_deref()).await? {
            Some((id, data)) => data.status(&id),
            None => Ok(
                json!({"engagement_id":owner,"set_id":null,"revision":0,"annual":[],"modified":[]}),
            ),
        }
    }
}

async fn open_snapshot(
    root: &Path,
    client: &Client,
    owner: &str,
    id: &str,
    full: bool,
) -> Result<feed::Published> {
    let receipt = artifacts::record(client, owner, id)
        .await?
        .context("NVD snapshot not found")?;
    ensure!(
        receipt["dataset_parser"] == feed::NVD,
        "expected a complete NVD snapshot"
    );
    feed::open(root, client, &receipt, full).await
}

async fn open_member(
    root: &Path,
    client: &Client,
    owner: &str,
    member: &Member,
    full: bool,
) -> Result<feed::Published> {
    let data = open_snapshot(root, client, owner, &member.snapshot_id, full).await?;
    ensure!(
        Member::from_snapshot(&data.snapshot, member.year, member.last_modified.clone())?
            == *member,
        "NVD snapshot differs from pin"
    );
    Ok(data)
}

#[derive(clap::Args)]
pub(crate) struct Pin {
    #[command(flatten)]
    proposal: Proposal,
    /// Only publish the exact selection returned by preview-nvd.
    #[arg(long)]
    review_id: Option<String>,
}

#[derive(clap::Args, Deserialize, JsonSchema)]
struct Proposal {
    /// Expected current revision. Start with zero for the first set.
    #[arg(long)]
    base: u32,
    /// Refuse publication if the notebook changed during staging.
    #[arg(long)]
    expected_engagement: Option<String>,
    /// Optional digest of the exact set on which this update was prepared.
    #[arg(long)]
    base_set_id: Option<String>,
    /// Select each annual snapshot, including years carried forward.
    #[arg(
        long,
        value_name = "YEAR=ID",
        required_unless_present = "modified",
        conflicts_with = "modified"
    )]
    #[serde(default)]
    annual: Vec<String>,
    /// Optional lastModifiedDate from the annual META.
    #[arg(long, value_name = "YEAR=TIME", requires = "annual")]
    #[serde(default)]
    annual_at: Vec<String>,
    /// Append a rolling NVD modified feed to the current selection.
    #[arg(long, requires = "modified_at")]
    modified: Option<String>,
    /// Offset-aware lastModifiedDate from the modified META.
    #[arg(long, requires = "modified")]
    modified_at: Option<String>,
    /// Replace the current rolling windows with the selected annual baseline.
    #[arg(long, requires = "annual")]
    #[serde(default)]
    rebase: bool,
}

fn by_year(flags: &[String]) -> Result<BTreeMap<u16, &str>> {
    let mut years = BTreeMap::new();
    ensure!(flags.len() <= MAX_ANNUAL, "too many annual files");
    for arg in flags {
        let (year, value) = arg.split_once('=').context("expected YEAR=VALUE")?;
        ensure!(
            year.len() == 4 && year.bytes().all(|c| c.is_ascii_digit()),
            "invalid NVD year"
        );
        let year: u16 = year.parse()?;
        ensure!(
            year >= 2002 && years.insert(year, value).is_none(),
            "invalid or repeated NVD year"
        );
    }
    Ok(years)
}

struct Candidate {
    annual: Vec<Member>,
    modified: Vec<Member>,
    unreconciled: Option<reconcile::Unreconciled>,
}

impl Candidate {
    fn matches(&self, prior: &Manifest) -> bool {
        self.annual == prior.annual && self.modified == prior.modified
    }
}

impl Proposal {
    fn validate(&self) -> Result<()> {
        // MCP does not go through clap's conflicts and required arguments.
        ensure!(
            self.annual.is_empty() == self.modified.is_some(),
            "choose annual files or a modified feed"
        );
        ensure!(
            self.modified.is_some() == self.modified_at.is_some(),
            "supply both modified and modified_at"
        );
        ensure!(
            !self.rebase || !self.annual.is_empty(),
            "rebase requires annual files"
        );
        ensure!(
            self.base_set_id.as_deref().is_none_or(is_digest),
            "invalid base set ID"
        );
        let annual = by_year(&self.annual)?;
        for id in annual.values() {
            store::validate_id(id)?;
        }
        for (year, at) in by_year(&self.annual_at)? {
            ensure!(
                annual.contains_key(&year),
                "META time without matching year"
            );
            instant(at)?;
        }
        if let Some(id) = &self.modified {
            store::validate_id(id)?;
            instant(
                self.modified_at
                    .as_deref()
                    .context("missing modified META time")?,
            )?;
        }
        Ok(())
    }

    async fn baseline(
        &self,
        root: &Path,
        client: &Client,
        owner: &str,
        prior: Option<&Manifest>,
    ) -> Result<(Vec<Member>, Option<reconcile::Unreconciled>)> {
        let ids = by_year(&self.annual)?;
        let times = by_year(&self.annual_at)?;
        let mut members = Vec::new();
        if let Some(previous) = prior {
            ensure!(
                previous.modified.is_empty() || self.rebase,
                "use --rebase to replace modified feeds"
            );
            ensure!(
                previous
                    .annual
                    .iter()
                    .all(|m| m.year.is_some_and(|year| ids.contains_key(&year))),
                "include every previously pinned annual year"
            );
        }
        let mut review = match prior {
            Some(previous) if !previous.modified.is_empty() => {
                Some(reconcile::Review::load(root, client, owner, previous).await?)
            }
            _ => None,
        };
        for (year, id) in ids {
            let mut data = open_snapshot(root, client, owner, id, true).await?;
            ensure!(!data.entries.is_empty(), "empty annual NVD snapshot");
            for cve in data.entries.keys() {
                ensure!(
                    cve_year(cve)? == year,
                    "CVE identifier outside the selected annual year"
                );
            }
            let mut member = Member::from_snapshot(
                &data.snapshot,
                Some(year),
                times.get(&year).map(|s| s.to_string()),
            )?;
            if let Some(old) = prior.and_then(|p| p.annual.iter().find(|m| m.year == Some(year))) {
                if old.snapshot_id == id && member.last_modified.is_none() {
                    member.last_modified.clone_from(&old.last_modified);
                }
                check_replacement(old, &member)?;
            }
            if let Some(review) = &mut review {
                review.compare(&mut data)?;
            }
            members.push(member);
        }
        Ok((members, review.map(reconcile::Review::finish)))
    }

    async fn append(
        &self,
        root: &Path,
        client: &Client,
        owner: &str,
        prior: &Manifest,
        id: &str,
    ) -> Result<Vec<Member>> {
        let data = open_snapshot(root, client, owner, id, true).await?;
        let next = Member::from_snapshot(&data.snapshot, None, self.modified_at.clone())?;
        let at = next.time()?.context("missing modified META time")?;
        let mut windows = prior.modified.clone();
        if let Some(last) = windows.last() {
            if last == &next {
                return Ok(windows);
            }
            let elapsed = at - last.time()?.context("missing previous META time")?;
            ensure!(elapsed.is_positive(), "modified META did not advance");
            ensure!(
                elapsed < WINDOW,
                "NVD modified window gap. Refresh annual files with --rebase"
            );
        } else {
            for member in &prior.annual {
                ensure!(
                    member.time()?.is_none_or(|t| t <= at),
                    "modified META predates the annual baseline"
                );
            }
        }
        ensure!(
            windows.len() < MAX_WINDOWS,
            "refresh annual files with --rebase after 32 modified feeds"
        );
        ensure!(
            !prior
                .annual
                .iter()
                .chain(&windows)
                .any(|m| m.snapshot_id == id || m.sha256 == next.sha256),
            "snapshot already belongs to this NVD set"
        );
        ensure!(
            windows.iter().map(|m| m.count).sum::<usize>() + next.count <= MAX_CHANGES,
            "refresh annual files with --rebase before exceeding 1000000 rolling records"
        );
        windows.push(next);
        Ok(windows)
    }

    fn request(&self) -> Result<String> {
        // Preserve the pre-preview serialization for retries after upgrade.
        Ok(store::sha256_hex(&serde_json::to_vec(&(
            self.base,
            &self.base_set_id,
            by_year(&self.annual)?,
            by_year(&self.annual_at)?,
            &self.modified,
            &self.modified_at,
            self.rebase,
        ))?))
    }

    async fn prepare(
        &self,
        root: &Path,
        client: &Client,
        owner: &str,
        base: Option<&(String, Manifest)>,
    ) -> Result<Candidate> {
        ensure!(
            self.expected_engagement
                .as_deref()
                .is_none_or(|id| id == owner),
            "engagement identity changed"
        );
        let prior = base.map(|(_, m)| m);
        ensure!(
            self.base == prior.map_or(0, |m| m.revision),
            "NVD base revision mismatch. Check nvd-status"
        );
        if let Some(expected) = &self.base_set_id {
            ensure!(
                base.is_some_and(|(id, _)| id == expected),
                "NVD base set changed"
            );
        }
        let (annual, modified, unreconciled) = if let Some(id) = self.modified.as_deref() {
            let prior = prior.context("pin annual NVD files first")?;
            (
                prior.annual.clone(),
                Box::pin(self.append(root, client, owner, prior, id)).await?,
                None,
            )
        } else {
            let (annual, unreconciled) =
                Box::pin(self.baseline(root, client, owner, prior)).await?;
            (annual, Vec::new(), unreconciled)
        };
        Ok(Candidate {
            annual,
            modified,
            unreconciled,
        })
    }
}

impl Pin {
    pub(crate) fn validate(&self) -> Result<()> {
        ensure!(
            self.review_id.as_deref().is_none_or(is_digest),
            "invalid NVD review ID"
        );
        self.proposal.validate()
    }

    // Executed on the recovered writer while holding the exclusive notebook
    // lock. Validation failures never move the head or hide the prior selection.
    pub(crate) async fn apply(self, root: &Path, client: &Client, owner: &str) -> Result<Value> {
        let current = resolve(client, owner, None).await?;
        let request = self.proposal.request()?;
        let replay = current
            .as_ref()
            .is_some_and(|(_, m)| m.request_sha256 == request);
        // Validate an exact retry against its original base. A request made
        // against a newer revision must instead supply a new review ID.
        let previous;
        let base = if replay {
            previous = match current
                .as_ref()
                .and_then(|(_, m)| m.previous_set_id.as_deref())
            {
                Some(id) => resolve(client, owner, Some(id)).await?,
                None => None,
            };
            previous.as_ref()
        } else {
            current.as_ref()
        };
        let candidate = self.proposal.prepare(root, client, owner, base).await?;
        if let Some(expected) = &self.review_id {
            let (id, _) = candidate.review(root, client, owner, base).await?;
            ensure!(
                &id == expected,
                "NVD review ID mismatch. Preview this selection again"
            );
        }
        if let Some((id, old)) = &current
            && candidate.matches(old)
        {
            let mut answer = old.status(id)?;
            answer["created"] = json!(false);
            if let Some(review) = self.review_id {
                answer["review_id"] = json!(review);
            }
            return Ok(answer);
        }
        ensure!(!replay, "inconsistent NVD replay");
        let Candidate {
            annual,
            modified,
            unreconciled,
        } = candidate;
        let revision = self.proposal.base;
        let manifest = Manifest {
            engagement_id: owner.to_owned(),
            revision: revision.checked_add(1).context("NVD revision overflow")?,
            previous_set_id: current.map(|(id, _)| id),
            pinned_unix_ms: (OffsetDateTime::now_utc().unix_timestamp_nanos() / 1_000_000)
                .try_into()?,
            request_sha256: request,
            unreconciled,
            annual,
            modified,
        };
        let text = serde_json::to_string(&manifest)?;
        let id = store::sha256_hex(text.as_bytes());
        let props: Vec<(&str, PropertyValue)> = vec![
            ("revision", i64::from(manifest.revision).into()),
            ("set_id", id.as_str().into()),
            ("manifest", text.into()),
        ];
        let write = write_batch()
            .var_as("set", g().add_n(LABEL, props))
            .var_as(
                "owned",
                g().n_with_label_where("TinybrainEngagement", SourcePredicate::eq("id", owner))
                    .add_e(EDGE, NodeRef::var("set"), Vec::<(&str, &str)>::new())
                    .count(),
            )
            .returning(["owned"]);
        let saved: Value = client.query(QueryRequest::write(write)).send().await?;
        ensure!(saved["owned"] == 1, "unexpected NVD set ownership count");
        let mut answer = manifest.status(&id)?;
        answer["created"] = json!(true);
        if let Some(review) = self.review_id {
            answer["review_id"] = json!(review);
        }
        Ok(answer)
    }
}

fn check_replacement(old: &Member, next: &Member) -> Result<()> {
    if let Some(time) = old.time()? {
        let incoming = next
            .time()?
            .context("supply the annual META time for this year")?;
        ensure!(
            incoming > time || (incoming == time && old.sha256 == next.sha256),
            "annual META rollback or conflict"
        );
    }
    if old.sha256 != next.sha256 {
        // Zone-less envelope timestamps are publisher wall times, not META
        // times. Only compare like fields when ordering manual annual pins.
        ensure!(
            lookup::timestamp(&next.edition)? > lookup::timestamp(&old.edition)?,
            "annual edition rollback or conflict"
        );
    }
    Ok(())
}
