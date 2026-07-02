import json
import os
import socket
import shutil
import threading
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from zeroconf import IPVersion, ServiceInfo, Zeroconf, ServiceBrowser

from .core import get_file_cas_path, get_all_cached_files, add_file_to_cas

DEFAULT_PORT = 8990

class KyrexP2PRequestHandler(BaseHTTPRequestHandler):
    """Simple HTTP Server exposing local CAS cache to peers."""
    def log_message(self, format, *args):
        # Suppress HTTP logging in console to avoid cluttering CLI
        pass

    def do_GET(self):
        if self.path == "/manifest":
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                files = get_all_cached_files()
                manifest = [{"hash": h, "filename": name, "size": sz} for h, name, sz in files]
                self.wfile.write(json.dumps(manifest).encode("utf-8"))
            except Exception as e:
                self.send_error(500, str(e))
                
        elif self.path.startswith("/has_wheel/"):
            hash_str = self.path.split("/")[-1]
            cas_path = get_file_cas_path(hash_str)
            exists = cas_path.exists()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"exists": exists}).encode("utf-8"))
            
        elif self.path.startswith("/wheels/"):
            hash_str = self.path.split("/")[-1]
            if hash_str.endswith(".whl"):
                hash_str = hash_str[:-4]
            cas_path = get_file_cas_path(hash_str)
            if cas_path.exists():
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(cas_path.stat().st_size))
                self.end_headers()
                with open(cas_path, "rb") as f:
                    shutil.copyfileobj(f, self.wfile)
            else:
                self.send_error(404, "Wheel not found")
        else:
            self.send_error(404, "Not found")

class KyrexP2PServer:
    """Manages the background HTTP sharing server and its mDNS registry."""
    def __init__(self, port=DEFAULT_PORT):
        self.port = port
        self.httpd = None
        self.zeroconf = None
        self.service_info = None
        self.server_thread = None

    def start(self) -> int:
        """Starts the server and registers mDNS advertisement. Returns actual port."""
        # Locate free port starting at port
        current_port = self.port
        while True:
            try:
                self.httpd = HTTPServer(('0.0.0.0', current_port), KyrexP2PRequestHandler)
                self.port = current_port
                break
            except OSError:
                current_port += 1
                if current_port > 65535:
                    raise RuntimeError("No free ports available for Kyrex sharing server.")

        # Start HTTP server thread
        self.server_thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.server_thread.start()

        # Register service in mDNS
        try:
            self.zeroconf = Zeroconf(ip_version=IPVersion.V4Only)
            local_ip = self._get_local_ip()
            self.service_info = ServiceInfo(
                "_kyrex._tcp.local.",
                f"Kyrex Local P2P Server.{self.port}._kyrex._tcp.local.",
                addresses=[socket.inet_aton(local_ip)],
                port=self.port,
                properties={"description": "Kyrex Local P2P Package Sharing"},
            )
            self.zeroconf.register_service(self.service_info)
        except Exception:
            # If mDNS registration fails, P2P still runs via direct connect
            pass

        return self.port

    def stop(self):
        """Stops the server and unregisters mDNS."""
        if self.zeroconf and self.service_info:
            try:
                self.zeroconf.unregister_service(self.service_info)
                self.zeroconf.close()
            except Exception:
                pass
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()

    def _get_local_ip(self) -> str:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(('10.255.255.255', 1))
            ip = s.getsockname()[0]
        except Exception:
            ip = '127.0.0.1'
        finally:
            s.close()
        return ip

class KyrexServiceListener:
    def __init__(self):
        self.peers = []

    def add_service(self, zc: Zeroconf, type_: str, name: str):
        info = zc.get_service_info(type_, name)
        if info:
            for addr in info.addresses:
                ip = socket.inet_ntoa(addr)
                # Ignore self loopback connection if same IP and port
                self.peers.append((ip, info.port))

    def remove_service(self, zc: Zeroconf, type_: str, name: str):
        pass

    def update_service(self, zc: Zeroconf, type_: str, name: str):
        pass

def discover_lan_peers(timeout_ms: int = 500) -> list[tuple[str, int]]:
    """Discovers active Kyrex share endpoints on the local network."""
    try:
        zc = Zeroconf(ip_version=IPVersion.V4Only)
        listener = KyrexServiceListener()
        _browser = ServiceBrowser(zc, "_kyrex._tcp.local.", listener)
        import time
        time.sleep(timeout_ms / 1000.0)
        zc.close()
        return list(set(listener.peers))
    except Exception:
        return []

def query_peer_for_wheel(ip: str, port: int, hash_str: str) -> bool:
    """Queries a peer to check if they have the specific wheel hash cached."""
    url = f"http://{ip}:{port}/has_wheel/{hash_str}"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=0.3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("exists", False)
    except Exception:
        return False

def download_wheel_from_peer(ip: str, port: int, hash_str: str, filename: str) -> Path | None:
    """Downloads a wheel from a peer directly into our local CAS."""
    url = f"http://{ip}:{port}/wheels/{hash_str}.whl"
    temp_dir = Path(os.environ.get("TEMP", "/tmp")) / "kyrex_downloads"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_file = temp_dir / filename
    
    try:
        with urllib.request.urlopen(url, timeout=10.0) as resp:
            with open(temp_file, "wb") as f:
                shutil.copyfileobj(resp, f)
        
        # Add downloaded file to local CAS
        _, dest_path, _ = add_file_to_cas(temp_file)
        try:
            temp_file.unlink()
        except OSError:
            pass
        return dest_path
    except Exception:
        if temp_file.exists():
            try:
                temp_file.unlink()
            except OSError:
                pass
        return None
