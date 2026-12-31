import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / ".local/bin/sessionizer"


@unittest.skipUnless(shutil.which("jq") and shutil.which("fzf"), "requires jq and fzf")
class SessionPickerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cache = self.root / "cache/rex-picker/sessions/local.tsv"
        self.pair = self.root / ".config/rex/picker-pair"
        self.pair.parent.mkdir(parents=True)
        self.pair.write_text("old\ncurrent\n")
        rex = self.root / "rex"
        rex.write_text(r'''#!/bin/bash
host=local
while [[ $# -gt 0 ]]; do
  case "$1" in
    --timeout) shift 2 ;;
    --autostart=false) shift ;;
    -S) host="$2"; shift 2 ;;
    *) break ;;
  esac
done
case "$1" in
  hosts) echo '{"hosts":[{"host":{"label":"mini"}},{"host":{"label":"offline"}}]}' ;;
  client)
    if [[ "$host" == offline ]]; then
      for _ in {1..100}; do
        [[ -f "$HOME/slow-peer" && ! -f "$HOME/seen" ]] || break
        sleep 0.03
      done
      if [[ -f "$HOME/slow-peer" && ! -f "$HOME/seen" ]]; then touch "$HOME/blocked"; fi
      exit 1
    fi
    if [[ "$host" == mini ]]; then
      touch "$HOME/probed"
      for _ in {1..100}; do
        [[ ! -f "$HOME/hold" ]] && break
        sleep 0.04
      done
      [[ ! -f "$HOME/down" ]] || exit 1
    fi
    echo '{"clients":[{"client_id":"other","info":{"label":"other","kind":"app"},"connection_state":"connected"},
      {"client_id":"'"$host"'","info":{"label":"desk","kind":"app"},"connection_state":"connected"}]}'
    ;;
  ls)
    if [[ "$host" == local && -f "$HOME/slow-local" ]]; then
      for _ in {1..100}; do
        [[ ! -f "$HOME/seen" ]] || break
        sleep 0.03
      done
      [[ -f "$HOME/seen" ]] || touch "$HOME/blocked"
    fi
    if [[ "$host" == mini && -f "$HOME/empty" ]]; then
      echo '{"sessions":[]}'
      exit 0
    fi
    echo '{"sessions":[{"session_id":"'"$host"'-id","label":"repo/branch"},{"session_id":"current","label":"shell"}]}' ;;
  -C) echo "$host $*" >> "$HOME/actions" ;;
  *) exit 2 ;;
esac
''')
        rex.chmod(0o755)

    def pick(self, query, client="local"):
        env = dict(os.environ, HOME=str(self.root), REX_BIN_DIR=str(self.root),
                   XDG_CACHE_HOME=str(self.root / "cache"),
                   FZF_DEFAULT_OPTS="--filter=" + query, FZF_DEFAULT_OPTS_FILE="",
                   REX_CLIENT="other")
        subprocess.run(["bash", str(SCRIPT), "--rex-sessions", "--session-id", "current",
                        "--picker-client", client], env=env, check=True, timeout=10)
        actions = self.root / "actions"
        return actions.read_text().strip() if actions.exists() else ""

    def enable_shared_ssh(self, endpoint="ssh://mini"):
        (self.root / ".ssh/control").mkdir(parents=True)
        rex = self.root / "rex"
        rex.write_text(rex.read_text().replace(
            '{"label":"mini"}', '{"label":"mini","endpoints":["' + endpoint + '"]}'))
        ssh = self.root / "ssh"
        ssh.write_text(r'''#!/bin/bash
if [[ "$1" == -G ]]; then
  printf 'controlmaster auto\ncontrolpath %s/.ssh/control/%s-hash\n' "$HOME" "$2"
  exit 0
fi
while [[ "$1" == -T || "$1" == -o ]]; do
  if [[ "$1" == -T ]]; then shift; else shift 2; fi
done
host="$1"
[[ "$2" == '~/.local/bin/rex' ]] || exit 2
shift 2
echo "$host $*" >> "$HOME/ssh-calls"
if [[ -f "$HOME/fail-ssh" ]]; then echo partial; exit 255; fi
if [[ "$4" == capture ]]; then echo preview; exit 0; fi
exec "$HOME/rex" -S "$host" "$@"
''')
        ssh.chmod(0o755)

    def test_shared_ssh_lists_selects_and_previews(self):
        self.enable_shared_ssh()
        self.assertEqual(self.pick("mini@repo/branch"),
                         "mini -C mini do session.select session_id=mini-id")
        env = dict(os.environ, HOME=str(self.root), REX_BIN_DIR=str(self.root),
                   REX_PREVIEW_BIN=str(self.root / "rex"))
        preview = ["bash", str(SCRIPT), "--rex-preview", "mini", "mini-id"]
        self.assertEqual(subprocess.check_output(preview, env=env, text=True), "preview\n")
        calls = (self.root / "ssh-calls").read_text().splitlines()
        self.assertEqual(calls, ["mini --autostart=false --timeout 4s " + cmd for cmd in (
            "client ls --json", "ls --json", "-C mini do session.select session_id=mini-id",
            "capture -s mini-id --trim")])
        self.assertNotEqual(subprocess.run(preview[:-1] + ["unsafe;id"], env=env).returncode, 0)
        self.assertEqual((self.root / "ssh-calls").read_text().splitlines(), calls)

    def test_failed_ssh_falls_back_without_partial_output(self):
        self.enable_shared_ssh()
        (self.root / "fail-ssh").touch()
        self.assertEqual(self.pick("mini@repo/branch"),
                         "mini -C mini do session.select session_id=mini-id")
        self.assertIn("session.select", (self.root / "ssh-calls").read_text())

    def test_custom_endpoint_keeps_native_transport(self):
        self.enable_shared_ssh("ssh://mini/other.sock")
        self.assertEqual(self.pick("mini@repo/branch"),
                         "mini -C mini do session.select session_id=mini-id")
        self.assertFalse((self.root / "ssh-calls").exists())

    def test_remote_route_and_history(self):
        self.assertEqual(self.pick("^🌐\\ mini@repo/branch$"),
                         "mini -C mini do session.select session_id=mini-id")
        self.assertEqual(self.pair.read_text(), "old\ncurrent\n")

    def test_host_filter_without_icon(self):
        self.assertEqual(self.pick("mini@repo/branch"),
                         "mini -C mini do session.select session_id=mini-id")

    def test_local_route_and_history(self):
        self.assertEqual(self.pick("^repo/branch$"),
                         "local -C local do session.select session_id=local-id")
        self.assertEqual(self.pair.read_text(), "local-id\ncurrent\n")

    def test_unresolved_source_never_targets_another_client(self):
        self.assertEqual(self.pick("mini@", "missing"), "")

    def test_offline_host_no_selection(self):
        self.assertEqual(self.pick("offline@"), "")
        self.assertEqual(self.pair.read_text(), "old\ncurrent\n")

    def wait_for_probe(self):
        for _ in range(200):
            if (self.root / "probed").exists() and not list(self.cache.parent.glob("probe.*")):
                return
            time.sleep(0.025)
        self.fail("background refresh did not finish")

    def test_cached_selection_before_refresh_and_confirmed_removal(self):
        self.pick("no-match")
        self.assertIn("mini@repo/branch", self.cache.read_text())
        self.assertEqual(self.cache.stat().st_mode & 0o077, 0)
        (self.root / "probed").unlink()
        (self.root / "empty").touch()
        hold = self.root / "hold"
        hold.touch()
        try:
            self.assertEqual(self.pick("mini@repo/branch"),
                             "mini -C mini do session.select session_id=mini-id")
            self.assertIn("mini@repo/branch", self.cache.read_text())
        finally:
            hold.unlink()
        self.wait_for_probe()
        self.assertEqual(self.cache.read_text(), "")

    def test_unchanged_or_failed_probe_preserves_snapshot(self):
        self.pick("no-match")
        before = self.cache.stat()
        for offline in (False, True):
            (self.root / "probed").unlink()
            if offline:
                (self.root / "down").touch()
            self.pick("no-match")
            self.wait_for_probe()
            self.assertEqual(self.cache.stat().st_mtime_ns, before.st_mtime_ns)
            self.assertEqual(self.cache.stat().st_ino, before.st_ino)

    def test_cache_isolated_by_invoking_client(self):
        self.pick("no-match")
        self.assertTrue(self.cache.exists())
        self.assertEqual(self.pick("mini@repo/branch", "missing"), "")

    def observe_first_remote_row(self):
        fzf = self.root / "fzf"
        fzf.write_text(r'''#!/bin/bash
while IFS= read -r row; do
  if [[ "$row" == *mini@repo/branch* ]]; then
    grep -q 'mini@repo/branch' "$XDG_CACHE_HOME/rex-picker/sessions/local.tsv" &&
      touch "$HOME/seen"
    exit 130
  fi
done
exit 1
''')
        fzf.chmod(0o755)
        self.pick("unused")
        self.assertTrue((self.root / "seen").exists())
        self.wait_for_probe()

    def test_publish_before_display_despite_slow_peer(self):
        (self.root / "slow-peer").touch()
        self.observe_first_remote_row()
        self.assertFalse((self.root / "blocked").exists())

    def test_warm_remote_does_not_wait_for_local_list(self):
        self.pick("no-match")
        (self.root / "probed").unlink()
        (self.root / "slow-local").touch()
        self.observe_first_remote_row()
        self.assertFalse((self.root / "blocked").exists())


@unittest.skipUnless(shutil.which("nvim"), "requires a Lua runtime via Neovim")
class LastSessionTests(unittest.TestCase):
    def test_local_and_remote_enqueue_the_same_mac_action(self):
        with tempfile.TemporaryDirectory() as folder:
            harness = Path(folder) / "check.lua"
            harness.write_text(r'''
local action, binding, source
local function noop() end
rex = {
  mode = noop, unbind = noop,
  bind = function(key, name) if key == "ctrl+q>l" then binding = name end end,
  action = function(spec)
    if spec.name == "last_session" then action = spec.run end
  end,
  exec = function(args)
    assert(args[2] == os.getenv("HOME") .. "/.config/sketchybar/plugins/rex_agents.py")
    assert(args[3] == "tasks" and args[4] == "last-session")
    source = args[5]
    return {ok=true}
  end,
}
dofile(".config/rex/init.lua")
assert(binding == "last_session")
action({server="remote", session_id="away"})
assert(source == "away")
action({session_id="here"})
assert(source == "here")
rex.exec = function() return {ok=false} end
assert(not pcall(action, {session_id="here"}))
''')
            subprocess.run(["nvim", "--headless", "-u", "NONE", "-i", "NONE", "-l", str(harness)],
                           cwd=SCRIPT.parents[2], env=dict(os.environ, HOME=folder),
                           check=True, timeout=10)


@unittest.skipUnless(shutil.which("nvim"), "requires a Lua runtime via Neovim")
class SessionPickerRoutingTests(unittest.TestCase):
    def test_remote_uses_client_and_local_keeps_fzf(self):
        with tempfile.TemporaryDirectory() as folder:
            harness = Path(folder) / "picker.lua"
            harness.write_text(r'''
local actions, bindings, queued, layers = {}, {}, 0, 0
rex = {
  mode = function() end,
  bind = function(key, name) bindings[key] = name end,
  action = function(spec) actions[spec.name] = spec.run end,
  client = {queue = function(name)
    assert(name == "session.switch")
    queued = queued + 1
  end},
}
dofile(".config/rex/init.lua")
local pick = actions[bindings["ctrl+q>f"]]
assert(bindings["ctrl+q>shift+f"] == "session.switch")
-- No session or block API exists here. A remote layer would fail the test.
pick({server="remote-host", session_id="away"})
assert(queued == 1)
rex.session = {
  view = function() return {session_id="here", active_window_id="win"} end,
  new_layer = function(opts)
    assert(opts.window_id == "win")
    local cmd = opts.layout.options.command
    assert(cmd[2] == os.getenv("HOME") .. "/.local/bin/sessionizer")
    assert(table.concat(cmd, " ", 3) == "--rex-sessions --picker-client mac --session-id here")
    layers = layers + 1
    return {}
  end,
}
rex.block = {call = function() return {} end}
rex.layout = {block = function(opts) return opts end}
pick({client_id="mac"})
pick({server="", client_id="mac"})
assert(queued == 1 and layers == 2)
''')
            subprocess.run(["nvim", "--headless", "-u", "NONE", "-i", "NONE", "-l", str(harness)],
                           cwd=SCRIPT.parents[2], env=dict(os.environ, HOME=folder),
                           check=True, timeout=10)
