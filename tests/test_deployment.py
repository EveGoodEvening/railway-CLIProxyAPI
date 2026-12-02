"""Final-image deployment gates; no real keys, provider calls, or cloud resources."""

import hashlib
import http.client
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
import uuid
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = os.environ.get("IMAGE", "cliproxyapi-railway:local")
PORT = 18080
APP = "/CLIProxyAPI/CLIProxyAPI"
BOOT = "/usr/local/lib/cliproxy/bootstrap.py"
KEY = 'fake-proxy-seed-#colon:quotes\'"-backslash\\-0123456789'
ROTATED = "fake-proxy-rotated"
ADMIN = "fake-fixture-administrator"
TOKEN = "fake-provider-token"
MARKER = "fake-private-input-do-not-log"
FAKE = {"type": "codex", "email": "fixture@example.invalid", "access_token": TOKEN, "disabled": True}
READ_STATE = """
from pathlib import Path
import hashlib, json, stat, yaml
base = Path('/data')
auth = base / 'auths'
config = base / 'config.yaml'
kv = auth / 'kv.db'
print(json.dumps({
    'config': yaml.safe_load(config.read_bytes()),
    'checksum': hashlib.sha256(config.read_bytes()).hexdigest(),
    'mode': stat.S_IMODE(config.stat().st_mode),
    'auth_mode': stat.S_IMODE(auth.stat().st_mode),
    'auth_tree': {str(p.relative_to(auth)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in auth.rglob('*') if p.is_file() and p != kv},
    'db_mode': stat.S_IMODE(kv.stat().st_mode),
}))
"""
DB_LOCK = """
import fcntl
with open('/data/auths/kv.db', 'rb') as db:
    try:
        fcntl.flock(db, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print('in use')
    else:
        print('not in use')
"""
KV_FIXTURE = """
package main

import (
    "bytes"
    "os"
    "time"

    bolt "go.etcd.io/bbolt"
)

func main() {
    seed := len(os.Args) == 3
    db, err := bolt.Open(os.Args[1], 0600, &bolt.Options{ReadOnly: !seed, Timeout: time.Second})
    if err != nil { panic(err) }
    defer db.Close()
    bucket, key := []byte("cpa_kv"), []byte("railway-persistence-fixture")
    // CLIProxyAPI v8.1.11 envelope: version byte, eight zero expiry bytes, payload.
    value := append([]byte{1, 0, 0, 0, 0, 0, 0, 0, 0}, []byte("synthetic persistent value")...)
    if seed {
        err = db.Update(func(tx *bolt.Tx) error { return tx.Bucket(bucket).Put(key, value) })
    } else {
        err = db.View(func(tx *bolt.Tx) error {
            b := tx.Bucket(bucket)
            if b == nil || !bytes.Equal(b.Get(key), value) { panic("persisted KV record missing or changed") }
            return nil
        })
    }
    if err != nil { panic(err) }
}
"""


def docker(*args, data=None, check=True, timeout=30):
    cmd = ("docker", *args)
    result = subprocess.run(cmd, input=data, capture_output=True, text=True, timeout=timeout)
    if check and result.returncode:
        # Do not echo arguments, stdout or stderr that could contain credential/config bytes.
        raise AssertionError(f"docker {args[0]} exited {result.returncode}")
    return result


def metadata(*args):
    return json.loads(docker(*args).stdout)[0]


def write(path, content):
    path.write_text(content, encoding="utf-8")
    path.chmod(0o600)


def bind(path, target="/data", read_only=False):
    return ("--mount", f"type=bind,src={path},dst={target}" + (",readonly" if read_only else ""))


def config(**sections):
    # JSON is a valid YAML document. This is intentionally independent of seeding code.
    return {
        "config-version": 8,
        "server": {"host": "", "port": PORT, "tls": {"enable": False},
                   "kv-store": {"disabled": False, "path": "/data/auths/kv.db"}},
        "management": {"allow-remote": False, "secret-key": "", "disable-control-panel": True},
        "access": {"api-keys": [KEY]},
        "oauth": {"auth-dir": "/data/auths", "providers": {"aistudio": {"ws-auth": True}}},
        **sections,
    }


def operator_script(name):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    return readme.split(f"<<'{name}'\n", 1)[1].split(f"\n{name}\n", 1)[0] + "\n"


class Deployment(unittest.TestCase):
    def setUp(self):
        self.name = f"cliproxy-check-{uuid.uuid4().hex[:12]}"
        # A bind source on tmpfs would correctly hit the production no-memory-volume gate.
        self.scratch = Path(self.enterContext(tempfile.TemporaryDirectory(dir=ROOT, prefix=".test-output-")))

    def no_leak(self, output):
        self.assertFalse(any(value in output for value in ("fake-proxy-", ADMIN, TOKEN, MARKER)),
                         "private fixture data appeared in logs")

    def start(self, mount=(), *, name=None, env=None, network="none", publish=False, command=(),
              entrypoint=None):
        name = name or self.name
        variables = {"PORT": str(PORT), "PROXY_API_KEY": KEY}
        if publish:
            # Keep normal upstream catalog mode but suppress outbound HTTP in this smoke test.
            variables.update(HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1")
        variables.update(env or {})
        flags = [flag for k, v in variables.items() if v is not None for flag in ("-e", f"{k}={v}")]
        docker("run", "-d", "--name", name, "--memory", "512m", "--network", network,
               *flags, *mount, *(("-p", f"127.0.0.1::{variables['PORT']}") if publish else ()),
               *(("--entrypoint", entrypoint) if entrypoint else ()), IMAGE, *command)
        return name

    @contextmanager
    def serving(self, mount, *, fixture=False, **kwargs):
        options = dict(entrypoint=APP, command=("-config", "/data/config.yaml", "-local-model")) if fixture else {}
        name = self.start(mount, **options, **kwargs)
        try:
            if fixture:
                request = self.loopback
            else:
                port = (kwargs.get("env") or {}).get("PORT", PORT)
                host_port = int(docker("port", name, f"{port}/tcp").stdout.strip().removeprefix("127.0.0.1:"))
                request = lambda *args: self.http_request(host_port, *args)
            deadline = time.monotonic() + 15
            while True:
                try:
                    if request("GET", "/healthz") == (200, {"status": "ok"}):
                        break
                except (OSError, http.client.HTTPException):
                    pass
                state = metadata("inspect", name)["State"]
                self.assertTrue(state["Running"], f"service exited during startup: {state['ExitCode']}")
                self.assertLess(time.monotonic(), deadline, "service never returned 200 /healthz")
                time.sleep(0.15)
            yield request
        finally:
            try:
                docker("stop", "--time", "4", name, timeout=8)
                logs = docker("logs", name)
                self.no_leak(logs.stdout + logs.stderr)
                state = metadata("inspect", name)["State"]
                self.assertEqual(state["ExitCode"], 0, "SIGTERM did not shut down upstream cleanly")
                self.assertFalse(state["OOMKilled"])
            finally:
                docker("rm", "-f", name, check=False)

    @staticmethod
    def http_request(port, method, path, key=None, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        headers = {"Host": "healthcheck.railway.app"}
        if key is not None:
            headers["Authorization"] = f"Bearer {key}"
        if body is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(body)
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            payload = response.read()
            return response.status, json.loads(payload) if payload and "json" in response.getheader("Content-Type", "") else None
        finally:
            conn.close()

    def loopback(self, method, path, key=None, body=None):
        # Execute the same request client *inside* the network-none fixture; no published port.
        import inspect
        import textwrap

        source = textwrap.dedent(inspect.getsource(self.http_request)).removeprefix("@staticmethod\n")
        args = (PORT, method, path, key, body)
        result = docker("exec", "-i", self.name, "python3", "-", check=False, timeout=4,
                        data=f"import http.client,json\n{source}\nprint(json.dumps(http_request{args!r}))\n")
        if result.returncode:
            raise OSError("fixture loopback HTTP request failed")
        return tuple(json.loads(result.stdout))

    def mount_python(self, mount, script):
        return docker("run", "--rm", "-i", "--network", "none", "--memory", "128m", *mount,
                      "--entrypoint", "python3", IMAGE, "-", data=script).stdout

    def exec_python(self, script, check=True, *, args=(), port=PORT):
        return docker("exec", "-i", "-e", f"PORT={port}", self.name, "python3", "-", *args,
                      data=script, check=check)

    def preflight(self, candidate, port=PORT):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        function = "preflight_config()" + readme.split("```bash\npreflight_config()", 1)[1].split("\nchecked_sha256=", 1)[0]
        result = subprocess.run(["bash", "-s", "--", IMAGE, str(candidate), str(port)],
                                input=function + '\npreflight_config "$@"\n',
                                capture_output=True, text=True, timeout=25)
        self.no_leak(result.stdout + result.stderr)
        return result

    def reject(self, reason, mount=(), **kwargs):
        name = self.start(mount, **kwargs)
        try:
            result = docker("wait", name, timeout=8)
            self.assertEqual(result.stdout.strip(), "1", "preflight did not exit nonzero")
            logs = docker("logs", name)
            text = logs.stdout + logs.stderr
            self.no_leak(text)
            self.assertEqual(text.strip(), f"bootstrap: {reason}")
        finally:
            docker("rm", "-f", name, check=False)

    def assert_proxy(self, request, key):
        for rejected in (None, "wrong-client-key"):
            self.assertEqual(request("GET", "/v1/models", rejected)[0], 401)
            self.assertEqual(request("GET", "/v1/ws", rejected)[0], 401)
        status, body = request("GET", "/v1/models", key)
        self.assertEqual(status, 200)
        self.assertEqual(body["data"], [])

    def assert_off(self, request):
        for path in ("/v8/management/config", "/v0/management/config", "/management.html"):
            self.assertEqual(request("GET", path)[0], 404, path)
            self.assertEqual(request("GET", path, KEY)[0], 404, path)

    def test_artifact_and_context(self):  # L1
        image = metadata("image", "inspect", IMAGE)["Config"]
        self.assertEqual(image["Entrypoint"], ["python3", BOOT])
        self.assertFalse(image.get("Cmd"))
        self.assertFalse(image.get("Volumes"))
        self.assertEqual(image["WorkingDir"], "/CLIProxyAPI")
        self.assertIn("PORT=8317", image["Env"])
        self.assertFalse(any(item.startswith(("PROXY_API_KEY=", "MANAGEMENT_PASSWORD=")) for item in image["Env"]))
        result = docker("run", "--rm", "--network", "none", "--entrypoint", APP, IMAGE, "-h")
        self.assertIn("Version: v8.1.11", result.stdout)
        self.mount_python((), "from pathlib import Path\n"
                          "assert not Path('/CLIProxyAPI/config.yaml').exists()\n"
                          "assert not Path('/CLIProxyAPI/.env').exists()\n"
                          "assert not Path('/data/config.yaml').exists()\n"
                          "assert not Path('/data/auths').exists()\n")
        context = self.scratch / "context"
        for item in (".dockerignore", "Dockerfile", "docker/bootstrap.py"):
            target = context / item
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / item, target)
        for item in (".env", "auths/token.json", "data/config.yaml", "config.yaml", ".git/marker", "docker/marker"):
            target = context / item
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(MARKER, encoding="utf-8")
        exported = self.scratch / "exported"
        docker("build", "--file", "-", "--output", f"type=local,dest={exported}", str(context),
               data="FROM scratch\nCOPY . /\n", timeout=60)
        files = {str(p.relative_to(exported)) for p in exported.rglob("*") if p.is_file()}
        self.assertEqual(files, {"Dockerfile", "docker/bootstrap.py"})

    def test_fresh_volume_recreation_and_private_rotation(self):  # L2, L5, L8, L9
        volume = self.name + "-state"
        network = self.name + "-bridge"
        docker("volume", "create", volume)
        self.addCleanup(docker, "volume", "rm", volume)
        # Docker does not publish ports on an internal network; the management fixture uses none.
        docker("network", "create", network)
        self.addCleanup(docker, "network", "rm", network)
        mount = ("--mount", f"type=volume,src={volume},dst=/data")
        options = {"network": network, "publish": True}

        with self.serving(mount, **options) as request:
            self.assertEqual(request("HEAD", "/healthz")[0], 200)
            self.assert_proxy(request, KEY)
            self.assert_off(request)
            entry = docker("exec", self.name, "cat", "/proc/1/cmdline").stdout.split("\x00")[:-1]
            self.assertEqual(entry, [APP, "-config", "/data/config.yaml"])
            self.assertEqual(self.exec_python(DB_LOCK).stdout.strip(), "in use")
            first = json.loads(self.exec_python(READ_STATE).stdout)
            self.assertEqual((first["mode"], first["auth_mode"], first["db_mode"]), (0o600, 0o700, 0o600))
            self.assertTrue(first["config"]["access"]["api-keys"] == [KEY], "seed did not round-trip")
            self.assertEqual(first["config"]["oauth"]["auth-dir"], "/data/auths")
            self.assertEqual(first["config"]["server"]["kv-store"]["path"], "/data/auths/kv.db")
            self.assertEqual(first["config"]["server"]["port"], PORT)
            uuid.UUID(first["config"]["server"]["server-id"])

            import_script = operator_script("IMPORT_CREDENTIAL")
            self.exec_python("from pathlib import Path\n"
                             "stage = Path('/data/auths/.incoming-fixture')\n"
                             f"stage.write_text({json.dumps(FAKE)!r})\n"
                             "stage.chmod(0o600)\n")
            result = docker("exec", "-i", self.name, "python3", "-", ".incoming-fixture", "fixture.json",
                            data=import_script)
            self.no_leak(result.stdout + result.stderr)
            self.exec_python("from pathlib import Path\n"
                             "p = Path('/data/auths/fixture.json')\n"
                             "assert p.stat().st_mode & 0o777 == 0o600\n"
                             "assert not Path('/data/auths/.incoming-fixture').exists()\n"
                             f"Path('/data/auths/.incoming-fixture').write_text({json.dumps(FAKE | {'access_token': TOKEN + '-other'})!r})\n")
            collision = docker("exec", "-i", self.name, "python3", "-", ".incoming-fixture", "fixture.json",
                               data=import_script, check=False)
            self.assertNotEqual(collision.returncode, 0)
            self.no_leak(collision.stdout + collision.stderr)
            self.exec_python("from pathlib import Path\nimport json\n"
                             "base = Path('/data/auths')\np = base / 'fixture.json'\n"
                             f"assert json.loads(p.read_bytes()) == {FAKE!r}\n"
                             "(base / '.incoming-fixture').unlink()\n")

        # Offline fixture mutation simulates refresh; it does not call a provider.
        self.mount_python(mount, "from pathlib import Path\nimport json\n"
                          "base = Path('/data/auths')\np = base / 'fixture.json'\n"
                          "record = json.loads(p.read_bytes())\n"
                          f"record['access_token'] = {TOKEN + '-refreshed'!r}\n"
                          "p.write_text(json.dumps(record))\n"
                          "(base / 'nested').mkdir(mode=0o700)\n"
                          "(base / 'nested' / 'state.sidecar').write_bytes(b'opaque test state')\n")
        baseline = json.loads(self.mount_python(mount, READ_STATE))
        self.assertEqual(baseline["checksum"], first["checksum"])
        self.assertEqual(set(baseline["auth_tree"]), {"fixture.json", "nested/state.sidecar"})
        for seed in (None, "fake-proxy-stale-seed-0123456789abcdef"):
            with self.serving(mount, env={"PROXY_API_KEY": seed}, **options) as request:
                self.assert_proxy(request, KEY)
                self.assert_off(request)
                self.assertEqual(self.exec_python(DB_LOCK).stdout.strip(), "in use")
                self.assertTrue(json.loads(self.exec_python(READ_STATE).stdout) == baseline,
                                "state changed across container recreation")

        self.start(mount, entrypoint="/bin/sleep", command=("infinity",))
        edit = operator_script("INSTALL_CONFIG")
        try:
            self.assertEqual(self.exec_python(DB_LOCK).stdout.strip(), "not in use")
            self.exec_python("from pathlib import Path\nimport yaml\n"
                             "staged = Path('/data/.config-edit')\nstaged.mkdir(mode=0o700)\n"
                             "source = yaml.safe_load(Path('/data/config.yaml').read_bytes())\n"
                             "source['management']['allow-remote'] = True\n"
                             "candidate = staged / 'config.yaml'\n"
                             "candidate.write_text(yaml.safe_dump(source))\ncandidate.chmod(0o600)\n")
            rejected = self.exec_python(edit, check=False, args=("unused",))
            self.assertNotEqual(rejected.returncode, 0)
            self.no_leak(rejected.stdout + rejected.stderr)
            self.assertIn("management API and panel must be disabled", rejected.stderr)
            self.assertTrue(json.loads(self.exec_python(READ_STATE).stdout) == baseline,
                            "invalid candidate changed live state")
            self.exec_python("from pathlib import Path\nimport yaml\n"
                             "candidate = Path('/data/.config-edit/config.yaml')\n"
                             "doc = yaml.safe_load(candidate.read_bytes())\n"
                             "doc['management']['allow-remote'] = False\n"
                             f"doc['server']['port'] = {PORT + 1}\n"
                             f"doc['access']['api-keys'] = [{ROTATED!r}]\n"
                             "candidate.write_text(yaml.safe_dump(doc, sort_keys=False))\n")
            candidate = self.scratch / "preflight.yaml"
            write(candidate, docker("exec", self.name, "cat", "/data/.config-edit/config.yaml").stdout)
            accepted = self.preflight(candidate, PORT + 1)
            self.assertEqual((accepted.returncode, accepted.stderr), (0, ""))
            digest = accepted.stdout.strip()
            self.assertEqual(digest, hashlib.sha256(candidate.read_bytes()).hexdigest())
            wrong_hash = self.exec_python(edit, check=False, args=("0" * 64,), port=PORT + 1)
            self.assertNotEqual(wrong_hash.returncode, 0)
            self.assertIn("Candidate changed since isolated preflight", wrong_hash.stderr)
            self.assertTrue(json.loads(self.exec_python(READ_STATE).stdout) == baseline,
                            "candidate that did not match the preflight changed live state")
            installed = self.exec_python(edit, args=(digest,), port=PORT + 1)
            self.no_leak(installed.stdout + installed.stderr)
        finally:
            docker("rm", "-f", self.name)
        rotated = json.loads(self.mount_python(mount, READ_STATE))
        self.assertNotEqual(rotated["checksum"], baseline["checksum"])
        self.assertEqual(rotated["auth_tree"], baseline["auth_tree"])
        self.assertEqual(rotated["config"]["server"]["server-id"], baseline["config"]["server"]["server-id"])
        with self.serving(mount, env={"PORT": str(PORT + 1)}, **options) as request:
            self.assert_proxy(request, ROTATED)
            self.assertEqual(request("GET", "/v1/models", KEY)[0], 401)
            self.assert_off(request)
            self.assertTrue(json.loads(self.exec_python(READ_STATE).stdout) == rotated,
                            "rotated config changed on recreation")

    def test_isolated_preflight_rejects_malformed_provider_value(self):
        candidate = self.scratch / "config.yaml"
        malformed = json.dumps(config(**{"api-keys": {"gemini": MARKER}}))
        write(candidate, malformed)
        rejected = self.preflight(candidate)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertEqual(rejected.stdout, "")
        self.assertEqual(rejected.stderr.strip(),
                         "bootstrap: pinned CLIProxyAPI did not accept the candidate in isolated startup")
        self.assertTrue(candidate.read_text() == malformed, "preflight rewrote the original candidate")
        self.assertEqual(set(self.scratch.iterdir()), {candidate}, "preflight wrote beside the candidate")

    def test_explicit_yaml_tag_is_rejected_without_leaking_or_writing_config(self):
        reason = "explicit YAML tags are unsupported"
        original = json.dumps(config(access={"api-keys": [MARKER]}))
        malformed = original.replace(f'"{MARKER}"', f'!!bool "{MARKER}"')
        live = self.scratch / "config.yaml"
        mount = bind(self.scratch)
        env = {"PROXY_API_KEY": None}

        write(live, malformed)
        self.reject(reason, mount, env=env)
        self.assertTrue(live.read_bytes() == malformed.encode(), "failed startup changed live config")
        self.assertEqual(set(self.scratch.iterdir()), {live}, "failed startup wrote state")

        write(live, original)
        staging = self.scratch / ".config-edit"
        staging.mkdir(mode=0o700)
        candidate = staging / "config.yaml"
        write(candidate, malformed)
        self.reject(reason, mount, env=env, command=("check-config",))
        self.assertTrue(live.read_bytes() == original.encode(), "private check changed live config")
        self.assertTrue(candidate.read_bytes() == malformed.encode(), "private check changed the candidate")

        rejected = self.preflight(candidate)
        self.assertEqual((rejected.returncode, rejected.stdout, rejected.stderr.strip()),
                         (1, "", f"bootstrap: {reason}"))
        self.assertTrue(live.read_bytes() == original.encode(), "preflight changed live config")
        self.assertTrue(candidate.read_bytes() == malformed.encode(), "preflight changed the candidate")

    def test_unusable_state(self):  # L3
        no_mount = "/data requires a writable persistent mount"
        self.reject(no_mount)
        self.reject(no_mount, env={"RAILWAY_VOLUME_MOUNT_PATH": "/data"})
        self.reject("/data cannot be a memory filesystem", ("--tmpfs", "/data"))
        self.reject("Railway volume must be mounted at /data", bind(self.scratch),
                    env={"RAILWAY_VOLUME_MOUNT_PATH": "/somewhere"})
        self.reject("unable to access writable persistent state or start CLIProxyAPI", bind(self.scratch, read_only=True))
        self.assertEqual(list(self.scratch.iterdir()), [])
        # Create /data in the container's own overlay via a stopped container commit-free copy.
        docker("create", "--name", self.name, "--network", "none", IMAGE)
        try:
            data_dir = self.scratch / "data"
            data_dir.mkdir()
            docker("cp", str(data_dir), f"{self.name}:/")
            docker("start", self.name)
            self.assertEqual(docker("wait", self.name, timeout=8).stdout.strip(), "1")
            self.assertEqual(docker("logs", self.name).stderr.strip(), f"bootstrap: {no_mount}")
        finally:
            docker("rm", "-f", self.name)
        target = self.scratch / "data"
        auth = target / "auths"
        auth.mkdir(mode=0o700)
        self.reject("nested mounts under /data are unsupported", (*bind(target), *bind(self.scratch, "/data/other")))
        cfg = target / "config.yaml"
        malformed = f"broken: [\"{MARKER}\"\n"
        for original, reason in (("", "config must be a nonempty v8 mapping"), (malformed, "invalid YAML config")):
            write(cfg, original)
            self.reject(reason, bind(target))
            self.assertTrue(cfg.read_text() == original, "failed boot modified config")
        cfg.unlink()
        cfg.symlink_to("/etc/hosts")
        self.reject("config and KV files must be private, regular, owner-readable and owner-writable", bind(target))
        self.assertEqual(str(cfg.readlink()), "/etc/hosts")
        cfg.unlink()
        auth.rmdir()
        auth.symlink_to("/tmp")
        self.reject("/data/auths must be a real mode-0700 directory", bind(target))
        self.assertEqual(str(auth.readlink()), "/tmp")
        auth.unlink()
        auth.mkdir(mode=0o700)
        orphan = auth / "orphan.json"
        write(orphan, json.dumps(FAKE))
        self.reject("auth state exists without config; restore the matching config", bind(target))
        self.assertFalse(cfg.exists())
        self.assertTrue(json.loads(orphan.read_bytes()) == FAKE, "failed boot changed orphan credential")
        write(cfg, json.dumps(config()))
        auth.chmod(0o500)
        self.reject("/data/auths must be a real mode-0700 directory", bind(target))
        auth.chmod(0o700)
        kv = auth / "kv.db"
        kv.symlink_to("/etc/hosts")
        self.reject("symlinks are unsupported under /data/auths", bind(target))
        self.assertEqual(str(kv.readlink()), "/etc/hosts")
        kv.unlink()
        write(kv, MARKER)
        kv.chmod(0o400)
        self.reject("config and KV files must be private, regular, owner-readable and owner-writable", bind(target))
        self.assertTrue(kv.read_text() == MARKER, "failed boot changed KV state")
        kv.unlink()
        cfg.chmod(0o400)
        self.reject("config and KV files must be private, regular, owner-readable and owner-writable", bind(target))
        self.assertTrue(json.loads(cfg.read_bytes()) == config(), "failed boot changed read-only config")

    def test_reject_unsafe_env(self):  # L4
        mount = bind(self.scratch)
        key_reason = "first boot requires a non-example PROXY_API_KEY of at least 32 printable ASCII characters without spaces"
        for key in (None, "", "your-api-key-1", "short", KEY + "\n", "${{secret(64, 'abcdef0123456789')}}"):
            with self.subTest(case="invalid seed"):
                self.reject(key_reason, mount, env={"PROXY_API_KEY": key})
                self.assertFalse((self.scratch / "config.yaml").exists())
        for port in ("", "abc", "1e4", "0", "65536", "-1"):
            with self.subTest(port=port):
                self.reject("PORT must be a decimal integer from 1 to 65535", mount, env={"PORT": port})
        for selector in ("MANAGEMENT_PASSWORD", "REMOTE_MANAGEMENT_KEY", "HOME_JWT", "home_jwt",
                         "PGSTORE_DSN", "pgstore_dsn", "GITSTORE_GIT_URL", "gitstore_git_url",
                         "OBJECTSTORE_ENDPOINT", "objectstore_endpoint"):
            with self.subTest(selector=selector):
                self.reject(f"unsupported environment variable: {selector}", mount, env={selector: MARKER})
        env_file = self.scratch / "dot-env"
        write(env_file, f"MANAGEMENT_PASSWORD={MARKER}\n")
        self.reject("/CLIProxyAPI/.env is unsupported", (*mount, *bind(env_file, "/CLIProxyAPI/.env", True)))
        self.assertFalse((self.scratch / "config.yaml").exists())

    def test_reject_unsafe_config(self):  # L6
        cases = []
        for key in ([], [""], [" \u2003 "], ["your-api-key-2"], [KEY, "\t"]):
            cases.append((config(access={"api-keys": key}), "access.api-keys must contain usable non-example keys"))
        for oauth, reason in (
            ({"auth-dir": "/tmp/auths"}, "oauth.auth-dir must be /data/auths"),
            ({"auth-dir": "/data/auths"}, "oauth.providers.aistudio.ws-auth must be true"),
            ({"auth-dir": "/data/auths", "providers": {"aistudio": {"ws-auth": False}}},
             "oauth.providers.aistudio.ws-auth must be true"),
        ):
            cases.append((config(oauth=oauth), reason))
        for field, value, reason in (
            ("kv-store", {"path": "/tmp/test.db"}, "server.kv-store must be enabled at /data/auths/kv.db"),
            ("kv-store", {"disabled": True, "path": "/data/auths/kv.db"}, "server.kv-store must be enabled at /data/auths/kv.db"),
            ("host", "127.0.0.1", "server.host must bind all interfaces (empty string)"),
            ("tls", {"enable": True}, "server.tls.enable must be false"),
            ("port", PORT + 1, "server.port must equal PORT"),
        ):
            cfg = config()
            cfg["server"][field] = value
            cases.append((cfg, reason))
        for field, value in (("allow-remote", True), ("secret-key", MARKER), ("disable-control-panel", False)):
            cfg = config()
            cfg["management"][field] = value
            cases.append((cfg, "management API and panel must be disabled"))
        for field, value in (("api-keys", [MARKER]), ("remote-management", {"secret-key": MARKER}), ("auth-dir", "/tmp/auths")):
            cases.append((config(**{field: value}), "legacy deployment fields are unsupported"))
        for legacy_ws_auth in (True, False):
            cases.append((config(**{"ws-auth": legacy_ws_auth}), "legacy deployment fields are unsupported"))
        cfg = self.scratch / "config.yaml"
        for data, reason in [*((json.dumps(obj), why) for obj, why in cases),
                              ('{"access": {"api-keys": [], "api-keys": []}}', "duplicate or merge YAML key"),
                              ("access: {api-keys: &keys []}\nextra: *keys\n", "YAML aliases are unsupported"),
                              ("access: {<<: {api-keys: []}}\n", "expected string YAML keys; no merges"),
                              (json.dumps(config()).replace(str(PORT), "5:1:20"), "server.port must equal PORT")]:
            with self.subTest(reason=reason):
                write(cfg, data)
                self.reject(reason, bind(self.scratch))
                self.assertTrue(cfg.read_text() == data, "failed validation replaced config")

    def test_isolated_v8_app_writes(self):  # L7, separate upstream-only fixture
        cfg = config(management={"allow-remote": False, "secret-key": ADMIN, "disable-control-panel": True})
        write(self.scratch / "config.yaml", json.dumps(cfg))
        (self.scratch / "auths").mkdir(mode=0o700)
        mount = bind(self.scratch)
        path = "/v8/management/config/routing/retry/request-retry"
        with self.serving(mount, fixture=True) as request:
            container = metadata("inspect", self.name)
            self.assertEqual(container["HostConfig"]["NetworkMode"], "none")
            self.assertFalse(container["HostConfig"]["PortBindings"])
            self.assertEqual(request("GET", "/management.html")[0], 404)
            for key in (None, KEY, "wrong-admin-key"):
                self.assertEqual(request("GET", "/v8/management/config", key)[0], 401)
            self.assertEqual(request("GET", "/v8/management/config", ADMIN)[0], 200)
            self.assertEqual(request("GET", "/v1/models", ADMIN)[0], 401)
            self.assert_proxy(request, KEY)
            credential = self.scratch / "auths" / "app-written.json"
            self.assertFalse(credential.exists())
            self.assertEqual(request("POST", "/v8/management/credentials?name=app-written.json", ADMIN, FAKE)[0], 200)
            self.assertTrue(json.loads(credential.read_bytes()) == FAKE, "v8 upload did not write credential contents")
            status, mutation = request("PUT", path, ADMIN, 7)
            self.assertEqual(status, 200)
            self.assertEqual((mutation["status"], mutation["config-version"]), ("ok", 8))
            self.assertEqual(request("GET", path, ADMIN), (200, 7))
            self.assertEqual(self.exec_python(DB_LOCK).stdout.strip(), "in use")
        first = json.loads(self.mount_python(mount, READ_STATE))
        self.assertEqual(first["config"]["routing"]["retry"]["request-retry"], 7)
        self.assertEqual(uuid.UUID(mutation["server-id"]), uuid.UUID(first["config"]["server"]["server-id"]))
        tool_dir = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="cliproxy-bbolt-fixture-")))
        (tool_dir / "go.mod").write_text("module fixture\n\ngo 1.25.0\n\nrequire go.etcd.io/bbolt v1.5.0\n")
        (tool_dir / "main.go").write_text(KV_FIXTURE)
        tool = tool_dir / "kv-fixture"
        subprocess.run(["go", "build", "-mod=mod", "-p=2", "-o", tool, "."], cwd=tool_dir, check=True, timeout=60,
                       env=os.environ | {"CGO_ENABLED": "0"})
        kv_mount = (*mount, *bind(tool, "/kv-fixture", True))

        def verify_kv(*args):
            docker("run", "--rm", "--network", "none", "--memory", "128m", *kv_mount,
                   "--entrypoint", "/kv-fixture", IMAGE, "/data/auths/kv.db", *args, timeout=8)

        verify_kv("seed")
        verify_kv()
        with self.serving(mount, fixture=True) as request:
            self.assert_proxy(request, KEY)
            self.assertEqual(request("GET", path, ADMIN), (200, 7))
            status, records = request("GET", "/v8/management/credentials", ADMIN)
            self.assertEqual(status, 200)
            self.assertIn("app-written.json", {item["name"] for item in records["files"]})
            self.assertEqual(self.exec_python(DB_LOCK).stdout.strip(), "in use")
        # Verify the logical record, not inode, stale page bytes or lock status.
        verify_kv()
        self.assertTrue(json.loads(self.mount_python(mount, READ_STATE)) == first,
                        "v8 app-written config or auth tree changed during recreation")


if __name__ == "__main__":
    unittest.main(verbosity=2)
