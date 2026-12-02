"""Seed and validate the Railway volume before replacing PID 1 with CLIProxyAPI."""

import os
import re
import stat
import sys
import tempfile
from pathlib import Path

import yaml

APP = Path("/CLIProxyAPI")
DATA = Path("/data")
CONFIG = DATA / "config.yaml"
AUTH = DATA / "auths"
KV = AUTH / "kv.db"
EXAMPLE_KEYS = {f"your-api-key-{i}" for i in range(1, 4)}
STORE_SELECTORS = ("HOME_JWT", "PGSTORE_DSN", "GITSTORE_GIT_URL", "OBJECTSTORE_ENDPOINT")


class InvalidState(Exception):
    """Only fixed, nonsecret diagnostics may be passed to this exception."""


def require(condition, message):
    if not condition:
        raise InvalidState(message)


class ConfigLoader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        require(not self.check_event(yaml.AliasEvent), "YAML aliases are unsupported")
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


def validate(path, port):
    try:
        cfg = yaml.load(path.read_text(encoding="utf-8"), Loader=ConfigLoader)
    except (yaml.YAMLError, ValueError, RecursionError):
        raise InvalidState("invalid YAML config") from None
    require(isinstance(cfg, dict), "config must be a nonempty v8 mapping")
    require(type(cfg.get("config-version")) is int and cfg["config-version"] == 8,
            "config-version must be 8")
    require(not cfg.keys() & {"host", "port", "tls", "kv-store", "auth-dir", "remote-management"}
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
    require(section(cfg, "oauth").get("auth-dir") == str(AUTH), "oauth.auth-dir must be /data/auths")
    keys = section(cfg, "access").get("api-keys")
    require(isinstance(keys, list) and bool(keys) and all(map(valid_key, keys)),
            "access.api-keys must contain usable non-example keys")
    mgmt = section(cfg, "management")
    require(mgmt.get("allow-remote") is False and mgmt.get("secret-key") == ""
            and mgmt.get("disable-control-panel") is True, "management API and panel must be disabled")


def runtime_port():
    for name in ("MANAGEMENT_PASSWORD", "REMOTE_MANAGEMENT_KEY", *STORE_SELECTORS,
                 *(key.lower() for key in STORE_SELECTORS)):
        require(not os.environ.get(name), f"unsupported environment variable: {name}")
    require(not os.path.lexists(APP / ".env"), "/CLIProxyAPI/.env is unsupported")
    port = os.environ.get("PORT", "")
    require(re.fullmatch(r"[0-9]{1,5}", port) and 1 <= int(port) <= 65535,
            "PORT must be a decimal integer from 1 to 65535")
    return int(port)


def require_mount():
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
                require(right.split()[0] not in {"tmpfs", "ramfs"}, "/data cannot be a memory filesystem")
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
        "management": {"allow-remote": False, "secret-key": "", "disable-control-panel": True},
        "access": {"api-keys": [key]},
        "oauth": {"auth-dir": str(AUTH)},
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
        key = os.environ.get("PROXY_API_KEY", "")
        require(valid_key(key) and re.fullmatch(r"[!-~]{32,}", key),
                "first boot requires a non-example PROXY_API_KEY of at least 32 printable ASCII characters without spaces")
    probe(DATA)
    AUTH.mkdir(mode=0o700, exist_ok=True)
    probe(AUTH)
    if not exists:
        seed(port, key)
    binary = APP / "CLIProxyAPI"
    os.chdir(APP)
    os.environ.pop("PROXY_API_KEY", None)
    os.execv(binary, [str(binary), "-config", str(CONFIG)])


def main():
    os.umask(0o077)
    try:
        port = runtime_port()
        require_mount()
        if sys.argv[1:] == ["check-config"]:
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
