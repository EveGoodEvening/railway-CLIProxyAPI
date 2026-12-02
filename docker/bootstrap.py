"""Seed and validate the Railway volume before replacing PID 1 with CLIProxyAPI."""

import hashlib
import http.client
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

APP = Path("/CLIProxyAPI")
BINARY = APP / "CLIProxyAPI"
DATA = Path("/data")
CONFIG = DATA / "config.yaml"
AUTH = DATA / "auths"
KV = AUTH / "kv.db"
EXAMPLE_KEYS = {f"your-api-key-{i}" for i in range(1, 4)}
BCRYPT_HASH = re.compile(r"\$2[aby]\$(?:0[4-9]|[12][0-9]|3[01])\$[./A-Za-z0-9]{53}")
STORE_SELECTORS = ("HOME_JWT", "PGSTORE_DSN", "GITSTORE_GIT_URL", "OBJECTSTORE_ENDPOINT")


class InvalidState(Exception):
    """Only fixed, nonsecret diagnostics may be passed to this exception."""


def require(condition, message):
    if not condition:
        raise InvalidState(message)


class ConfigLoader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        require(not self.check_event(yaml.AliasEvent), "YAML aliases are unsupported")
        # Reject explicit tags before constructors can interpret or expose the scalar.
        require(getattr(self.peek_event(), "tag", None) is None, "explicit YAML tags are unsupported")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        mapping = {}
        for key_node, value_node in node.value:
            require(key_node.tag == "tag:yaml.org,2002:str", "expected string YAML keys; no merges")
            key = self.construct_object(key_node, deep=deep)
            require(key not in mapping and key != "<<", "duplicate or merge YAML key")
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


# PyYAML resolves YAML 1.1 sexagesimal integers (e.g. 2:30); upstream's Go
# decoder does not. Require plain decimal notation for the guarded integers.
ConfigLoader.add_constructor(
    "tag:yaml.org,2002:int",
    lambda loader, node: int(node.value) if re.fullmatch(r"0|[1-9][0-9]*", node.value) else node.value,
)


def valid_key(key):
    return (
        isinstance(key, str)
        and key.isprintable()
        and bool(key)
        and not any(c.isspace() for c in key)
        and key not in EXAMPLE_KEYS
        and "${{" not in key
    )


def valid_admin_key(key):
    return (isinstance(key, str) and re.fullmatch(r"[!-~]{32,72}", key)
            and "${{" not in key and not BCRYPT_HASH.fullmatch(key))


def validate(path, port):
    try:
        cfg = yaml.load(path.read_text(encoding="utf-8"), Loader=ConfigLoader)
    except (yaml.YAMLError, ValueError, RecursionError):
        raise InvalidState("invalid YAML config") from None
    require(isinstance(cfg, dict), "config must be a nonempty v8 mapping")
    require(type(cfg.get("config-version")) is int and cfg["config-version"] == 8,
            "config-version must be 8")
    require(not cfg.keys() & {"host", "port", "tls", "kv-store", "auth-dir", "remote-management", "ws-auth"}
            and isinstance(cfg.get("api-keys", {}), dict), "legacy deployment fields are unsupported")

    def section(parent, name):
        value = parent.get(name)
        require(isinstance(value, dict), f"expected v8 {name} mapping")
        return value

    server = section(cfg, "server")
    require(server.get("host") == "", "server.host must bind all interfaces (empty string)")
    require(type(server.get("port")) is int and server["port"] == port, "server.port must equal PORT")
    require(section(server, "tls").get("enable") is False, "server.tls.enable must be false")
    kv = section(server, "kv-store")
    require(kv.get("path") == str(KV) and kv.get("disabled", False) is False,
            "server.kv-store must be enabled at /data/auths/kv.db")
    oauth = section(cfg, "oauth")
    require(oauth.get("auth-dir") == str(AUTH), "oauth.auth-dir must be /data/auths")
    providers = oauth.get("providers", {})
    studio = providers.get("aistudio", {}) if isinstance(providers, dict) else {}
    require(isinstance(studio, dict) and studio.get("ws-auth") is True,
            "oauth.providers.aistudio.ws-auth must be true")
    access = cfg.get("access", {})
    require(isinstance(access, dict), "expected v8 access mapping")
    keys = access.get("api-keys", [])
    require(isinstance(keys, list) and all(map(valid_key, keys)),
            "access.api-keys must be a list of usable non-example keys")
    mgmt = section(cfg, "management")
    secret = mgmt.get("secret-key", "")
    require((secret == "" and mgmt.get("allow-remote", False) is False)
            or valid_admin_key(secret) or (isinstance(secret, str) and BCRYPT_HASH.fullmatch(secret)),
            "management.secret-key must be a usable Admin Key or bcrypt hash unless remote management is off")


def runtime_port():
    for name in ("MANAGEMENT_PASSWORD", "REMOTE_MANAGEMENT_KEY", *STORE_SELECTORS,
                 *(key.lower() for key in STORE_SELECTORS)):
        require(not os.environ.get(name), f"unsupported environment variable: {name}")
    require(not os.path.lexists(APP / ".env"), "/CLIProxyAPI/.env is unsupported")
    port = os.environ.get("PORT", "")
    require(re.fullmatch(r"[0-9]{1,5}", port) and 1 <= int(port) <= 65535,
            "PORT must be a decimal integer from 1 to 65535")
    return int(port)


def require_mount(*, scratch=False):
    require(os.environ.get("RAILWAY_VOLUME_MOUNT_PATH", str(DATA)) == str(DATA),
            "Railway volume must be mounted at /data")
    require(stat.S_ISDIR(DATA.lstat().st_mode) if os.path.lexists(DATA) else False,
            "/data requires a writable persistent mount")
    found = False
    with open("/proc/self/mountinfo", encoding="utf-8") as mounts:
        for line in mounts:
            left, right = line.split(" - ", 1)
            mountpoint = left.split()[4]
            require(not mountpoint.startswith("/data/"), "nested mounts under /data are unsupported")
            if mountpoint == str(DATA):
                memory = right.split()[0] in {"tmpfs", "ramfs"}
                if scratch:
                    require(memory, "preflight requires a disposable /data memory mount")
                else:
                    require(not memory, "/data cannot be a memory filesystem")
                found = True
    require(found, "/data requires a writable persistent mount")


def private_file(path):
    mode = path.lstat().st_mode
    require(stat.S_ISREG(mode) and not mode & 0o077 and mode & 0o600 == 0o600,
            "config and KV files must be private, regular, owner-readable and owner-writable")


def probe(directory):
    require(directory.stat().st_mode & 0o222, "volume directories must be writable")
    with tempfile.TemporaryFile(dir=directory):
        pass


def seed(port, key):
    cfg = {
        "config-version": 8,
        "server": {
            "host": "", "port": port, "tls": {"enable": False},
            "kv-store": {"disabled": False, "path": str(KV)}, "discovery": {"enabled": False},
        },
        "management": {
            "allow-remote": True, "secret-key": key,
            "disable-control-panel": False, "disable-auto-update-panel": True,
        },
        "access": {"api-keys": []},
        "oauth": {"auth-dir": str(AUTH), "providers": {"aistudio": {"ws-auth": True}}},
        "observability": {"logs": {"debug": False, "logging-to-file": False, "request-log": False},
                          "pprof": {"enable": False}},
        "plugins": {"enabled": False},
    }
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=DATA, prefix=".seed-") as tmp:
        yaml.safe_dump(cfg, tmp, sort_keys=False)
        tmp.flush()
        os.fsync(tmp.fileno())
        # Same-filesystem install without clobbering a config that appeared after preflight.
        try:
            os.link(tmp.name, CONFIG)
        except FileExistsError:
            raise InvalidState("config appeared during initialization; retry without editing the volume") from None
    fd = os.open(DATA, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def bootstrap(port):
    exists = os.path.lexists(CONFIG)
    if exists:
        private_file(CONFIG)
        validate(CONFIG, port)
        os.close(os.open(CONFIG, os.O_RDWR | os.O_NOFOLLOW))
    if os.path.lexists(AUTH):
        mode = AUTH.lstat().st_mode
        require(stat.S_ISDIR(mode) and stat.S_IMODE(mode) == 0o700, "/data/auths must be a real mode-0700 directory")
        require(exists or not any(AUTH.iterdir()), "auth state exists without config; restore the matching config")
        for directory, dirs, files in os.walk(AUTH):
            require(not any((Path(directory) / name).is_symlink() for name in (*dirs, *files)),
                    "symlinks are unsupported under /data/auths")
    if os.path.lexists(KV):
        private_file(KV)
        os.close(os.open(KV, os.O_RDWR | os.O_NOFOLLOW))
    if not exists:
        key = os.environ.get("ADMIN_KEY", "")
        require(valid_admin_key(key),
                "first boot requires an ADMIN_KEY of 32 to 72 printable ASCII characters without spaces")
    probe(DATA)
    AUTH.mkdir(mode=0o700, exist_ok=True)
    probe(AUTH)
    if not exists:
        seed(port, key)
    os.chdir(APP)
    os.environ.pop("ADMIN_KEY", None)
    os.execv(BINARY, [str(BINARY), "-config", str(CONFIG)])


def preflight(port, digest):
    # Called only by the operator's network-none Docker run. Never use live state or env.
    require_mount(scratch=True)
    require(not any(DATA.iterdir()), "preflight requires empty /data")
    data = Path("/candidate.yaml").read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, "candidate differs from its submitted hash")
    with CONFIG.open("xb") as file:
        file.write(data)
    validate(CONFIG, port)
    AUTH.mkdir(mode=0o700)

    # Upstream reports some parser errors with raw values. Suppress only this
    # disposable child's output; no change to the diagnostics of the real service.
    with subprocess.Popen([BINARY, "-config", CONFIG], cwd=DATA, env={"HOME": str(DATA), "TMPDIR": "/tmp"},
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as child:
        deadline = time.monotonic() + 15
        try:
            while child.poll() is None and time.monotonic() < deadline:
                connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
                try:
                    connection.request("HEAD", "/healthz")
                    with connection.getresponse() as response:
                        if response.status == 200:
                            return
                except (OSError, http.client.HTTPException):
                    pass
                finally:
                    connection.close()
                time.sleep(0.1)
            raise InvalidState("pinned CLIProxyAPI did not accept the candidate in isolated startup")
        finally:
            child.terminate()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def main():
    os.umask(0o077)
    try:
        port = runtime_port()
        args = sys.argv[1:]
        if len(args) == 2 and args[0] == "preflight":
            preflight(port, args[1])
            return
        require_mount()
        if args == ["check-config"]:
            # Fixed staging path for the private operator procedure. No writes or server start.
            staging = DATA / ".config-edit"
            mode = staging.lstat().st_mode
            require(stat.S_ISDIR(mode) and stat.S_IMODE(mode) == 0o700,
                    "expected private /data/.config-edit directory")
            candidate = staging / "config.yaml"
            private_file(candidate)
            validate(candidate, port)
        else:
            require(len(sys.argv) == 1, "unexpected bootstrap arguments")
            bootstrap(port)
    except InvalidState as error:
        sys.exit(f"bootstrap: {error}")
    except OSError:
        sys.exit("bootstrap: unable to access writable persistent state or start CLIProxyAPI")


if __name__ == "__main__":
    main()
