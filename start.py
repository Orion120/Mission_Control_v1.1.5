import threading
import time
from http.server import ThreadingHTTPServer  # Upgraded from HTTPServer
import socketserver
import cp
from server import MissionControlHandler
import collector

# 1. Background Web Server Thread
def run_web_server():
    try:
        server_address = ('0.0.0.0', 8000)
        
        # Subclass ThreadingHTTPServer so long-running POSTs don't block the UI
        class ReusableHTTPServer(ThreadingHTTPServer):
            allow_reuse_address = True
            
            def server_bind(self):
                # Bypass FQDN lookup to prevent IDNA crash
                socketserver.TCPServer.server_bind(self)
                self.server_name = "mission-control"
                self.server_port = self.server_address[1]
                
        httpd = ReusableHTTPServer(server_address, MissionControlHandler)
        cp.log("Mission Control: Web server running on port 8000")
        httpd.serve_forever()
    except Exception as e:
        cp.log(f"Mission Control: FATAL WEB SERVER ERROR: {e}")

# 2. Background Data Collector Thread
def run_collector():
    cp.log("Mission Control: Background telemetry collector started")
    while True:
        try:
            collector.get_mission_control_metrics()
        except Exception as e:
            cp.log(f"Mission Control: Background collector loop exception: {e}")
        time.sleep(1.5)

if __name__ == '__main__':
    try:
        cp.log("Mission Control: Starting supervisor threads...")

        server_thread = threading.Thread(target=run_web_server)
        server_thread.daemon = True
        server_thread.start()

        collector_thread = threading.Thread(target=run_collector)
        collector_thread.daemon = True
        collector_thread.start()

        cp.log("Mission Control: Supervisor running successfully")

        while True:
            time.sleep(10)
            
    except Exception as e:
        cp.log(f"Mission Control Fatal Boot Error: {e}")