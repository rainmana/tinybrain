#!/usr/bin/env python3
"""Exercise a real v3 executable using synthetic data in a disposable directory.

Records observations; does not certify v4 parity and makes no remote requests.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import selectors
import sqlite3
import subprocess
import tempfile


class MCP:
    def __init__(self, binary, db):
        env = dict(os.environ, TINYBRAIN_DB_PATH=str(db))
        self.log = tempfile.TemporaryFile()
        self.p = subprocess.Popen([str(binary)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=self.log, text=True, env=env)
        self.seq = 0

    def request(self, method, params):
        self.seq += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.seq,
                                      "method": method, "params": params}) + "\n")
        self.p.stdin.flush()
        with selectors.DefaultSelector() as sel:
            sel.register(self.p.stdout, selectors.EVENT_READ)
            if not sel.select(15):
                raise RuntimeError(f"MCP timed out: {method}")
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError("MCP exited without response")
        result = json.loads(line)
        assert result["id"] == self.seq
        return result

    def tool(self, tool_name, **args):
        reply = self.request("tools/call", {"name": tool_name, "arguments": args})
        if "error" in reply:
            return reply
        return json.loads(reply["result"]["content"][0]["text"])

    def close(self):
        self.p.stdin.close()
        try:
            self.p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        self.log.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--binary", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    out = {"binary_sha256": hashlib.sha256(args.binary.read_bytes()).hexdigest(),
           "scope": "v3 synthetic MCP workflow only; no v4 verification"}
    with tempfile.TemporaryDirectory(prefix="tinybrain-audit-") as tmp:
        db = Path(tmp) / "memory.db"
        m = MCP(args.binary, db)
        try:
            out["initialize"] = m.request("initialize", {"protocolVersion": "2024-11-05",
                "capabilities": {}, "clientInfo": {"name": "phase-zero-probe", "version": "1"}})
            tools = sorted(m.request("tools/list", {})["result"]["tools"], key=lambda t: t["name"])
            (args.output / "legacy-tools.json").write_text(json.dumps(tools, indent=2) + "\n")
            a = m.tool("create_session", name="Synthetic engagement A", task_type="security_review")
            b = m.tool("create_session", name="Synthetic engagement B", task_type="security_review")
            ma = m.tool("store_memory", session_id=a["id"], title="alpha needle",
                        content="Original HTTP observation", category="evidence")
            mb = m.tool("store_memory", session_id=b["id"], title="beta needle",
                        content="Other engagement", category="evidence")
            assert m.tool("get_memory", memory_id=ma["id"])["content"] == "Original HTTP observation"
            out["stored_and_retrieved"] = True
            out["unscoped_search"] = m.tool("search_memories", query="needle", search_type="exact")
            out["cross_session_relationship"] = m.tool("create_relationship", source_entry_id=ma["id"],
                target_entry_id=mb["id"], relationship_type="references")
            out["exact_wildcard"] = m.tool("search_memories", query="%", search_type="exact")
            out["embedding"] = m.tool("generate_embedding", text="original observation")
            out["unknown_cwe_mapping"] = m.tool("map_to_cve", session_id=a["id"], cwe_id="CWE-999999")
            out["owasp"] = m.tool("query_owasp", query="access control")
            out["export"] = m.tool("export_session_data", session_id=a["id"])
            out["unknown_tool"] = m.tool("phase_zero_nonexistent")
            out["resources"] = m.request("resources/list", {})
            out["prompts"] = m.request("prompts/list", {})
            out["tool_count_including_aliases"] = len(tools)
            saved_id = ma["id"]
        finally:
            m.close()
        m = MCP(args.binary, db)
        try:
            reread = m.tool("get_memory", memory_id=saved_id)
            assert reread["content"] == "Original HTTP observation"
            out["restart_preserved_content"] = True
            with sqlite3.connect(db) as conn:
                out["actual_tables"] = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
                out["stored_cve_mappings"] = conn.execute("SELECT cwe_id,cve_list,source,confidence FROM cve_mappings").fetchall()
        finally:
            m.close()
    (args.output / "legacy-probe.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({k: out[k] for k in ["scope", "tool_count_including_aliases", "stored_and_retrieved", "restart_preserved_content"]}))


if __name__ == "__main__":
    main()
