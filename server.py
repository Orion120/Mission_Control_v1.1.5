import json
import os
import cp
import configparser
import ipaddress
from urllib.parse import urlparse, parse_qs
from http.server import SimpleHTTPRequestHandler
import collector


class MissionControlHandler(SimpleHTTPRequestHandler):

    # --------------------------------------------------------
    # GET Endpoints (Telemetry, Hardware Info, Help, Towers)
    # --------------------------------------------------------
    def do_GET(self):
        # 1. Telemetry Polling
        if self.path == '/api/status':
            try:
                data = collector.latest_metrics or collector.get_mission_control_metrics()
                self._send_json(200, data)
            except Exception as e:
                cp.log(f"Mission Control: /api/status error: {e}")
                self._send_json(500, {"error": str(e)})

        # 2. Device Info Modal
        elif self.path == '/api/info':
            try:
                config = configparser.ConfigParser()
                config.read('package.ini')

                section = next(
                    (s for s in config.sections() if s.startswith('Mission_Control')),
                    'Mission_Control'
                )
                v_maj = config.get(section, 'version_major', fallback='1')
                v_min = config.get(section, 'version_minor', fallback='1')
                v_patch = config.get(section, 'version_patch', fallback='4')
                app_version = f"v{v_maj}.{v_min}.{v_patch}"

                info = {
                    "model": cp.get_router_model() or "Unknown",
                    "serial_number": cp.get_serial_number() or "Unknown",
                    "mac_address": cp.get_mac(format_with_colons=True) or "Unknown",
                    "firmware": cp.get_firmware_version() or "Unknown",
                    "app_version": app_version
                }
                self._send_json(200, info)
            except Exception as e:
                cp.log(f"Mission Control: /api/info error: {e}")
                self._send_json(500, {"success": False, "error": str(e)})

        # 3. Help Modal Documentation
        elif self.path == '/api/help':
            try:
                with open('readme.md', 'r') as f:
                    content = f.read()
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain')
                self.end_headers()
                self.wfile.write(content.encode('utf-8'))
            except Exception as e:
                cp.log(f"Mission Control: /api/help error: {e}")
                self._send_json(500, {"error": "readme.md not found"})

        # 4. Live Serving Cell + Nearest Distinct Tower Poles
        elif self.path.startswith('/api/live-neighbors'):
            try:
                import tower_finder

                parsed_url = urlparse(self.path)
                params = parse_qs(parsed_url.query)

                lat = params.get('lat', [None])[0]
                lon = params.get('lon', [None])[0]

                if lat in ('N/A', None, '') or lon in ('N/A', None, ''):
                    data = collector.latest_metrics or collector.get_mission_control_metrics()
                    rf_quality = data.get('rf_quality', {})
                    lat = rf_quality.get('latitude')
                    lon = rf_quality.get('longitude')

                if lat not in ('N/A', None, '') and lon not in ('N/A', None, ''):
                    raw_primary = cp.get_wan_primary_device()
                    primary_wan = raw_primary if raw_primary and str(raw_primary) != 'None' else 'mdm-0'
                    diag = cp.get_wan_modem_diagnostics(primary_wan) or {}
                    sig = cp.get_signal_strength(primary_wan) or {}

                    live_cell_id = diag.get('CELL_ID', '')
                    live_rsrp = sig.get('rsrp', diag.get('RSRP', 'N/A'))
                    live_rsrq = sig.get('rsrq', diag.get('RSRQ', 'N/A'))
                    live_band = sig.get('rf_band', diag.get('RFBAND', 'N/A'))

                    if hasattr(tower_finder, 'find_serving_and_nearby_towers'):
                        neighbors = tower_finder.find_serving_and_nearby_towers(
                            lat, lon, live_cell_id, live_rsrp, live_rsrq, live_band
                        )
                    elif hasattr(tower_finder, 'find_serving_and_strongest_towers'):
                        neighbors = tower_finder.find_serving_and_strongest_towers(
                            lat, lon, live_cell_id, live_rsrp, live_rsrq, live_band
                        )
                    else:
                        neighbors = tower_finder.find_top_3_towers(lat, lon)
                else:
                    neighbors = []

                self._send_json(200, neighbors)
            except Exception as e:
                cp.log(f"Mission Control: /api/live-neighbors error: {e}")
                self._send_json(500, {"error": str(e)})

        # 5. Fallback Nearest Cell Towers Endpoint
        elif self.path.startswith('/api/towers'):
            try:
                import tower_finder

                parsed_url = urlparse(self.path)
                params = parse_qs(parsed_url.query)

                lat = params.get('lat', [None])[0]
                lon = params.get('lon', [None])[0]

                if lat in ('N/A', None, '') or lon in ('N/A', None, ''):
                    data = collector.latest_metrics or collector.get_mission_control_metrics()
                    rf_quality = data.get('rf_quality', {})
                    lat = rf_quality.get('latitude')
                    lon = rf_quality.get('longitude')

                if lat not in ('N/A', None, '') and lon not in ('N/A', None, ''):
                    towers = tower_finder.find_top_3_towers(lat, lon)
                else:
                    towers = []

                self._send_json(200, towers)
            except Exception as e:
                cp.log(f"Mission Control: /api/towers error: {e}")
                self._send_json(500, {"error": str(e)})

        # 6. Serve Frontend Assets (index.html, static/css, static/js)
        else:
            super().do_GET()

    # --------------------------------------------------------
    # POST Endpoints (Band Mask, Reboot, Speedtest, Ping)
    # --------------------------------------------------------
    def do_POST(self):
        cp.log(f"Mission Control: Incoming POST request for path: {self.path}")

        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length) if content_length > 0 else b'{}'

        # 1. Band Masking Endpoint
        if '/api/band-mask' in self.path:
            try:
                payload = json.loads(body.decode('utf-8'))
                raw_band = payload.get('band', '')
                masked = payload.get('masked', False)

                raw_primary = cp.get_wan_primary_device()
                primary_wan = raw_primary if raw_primary and str(raw_primary) != 'None' else 'mdm-0'
                active_rule_uid = cp.get(f'status/wan/devices/{primary_wan}/info/config_id')

                if not active_rule_uid:
                    raise Exception("Could not determine active profile UID.")

                if raw_band.lower().startswith('n'):
                    mask_path_bands = f'config/wan/rules2/{active_rule_uid}/modem/five_g_bands_nsa'
                    formatted_band = raw_band.lower()
                elif raw_band.lower().startswith('b'):
                    mask_path_bands = f'config/wan/rules2/{active_rule_uid}/modem/four_g_bands'
                    formatted_band = raw_band.upper()
                else:
                    raise Exception("Invalid band format received.")

                mask_path_enable = f'config/wan/rules2/{active_rule_uid}/modem/band_mask_enable'

                raw_active = cp.get(mask_path_bands)
                if isinstance(raw_active, list):
                    active_masks = [str(x).strip() for x in raw_active if str(x).strip()]
                else:
                    active_masks = [b.strip() for b in str(raw_active or "").replace(',', ' ').split() if b.strip()]

                if masked and formatted_band not in active_masks:
                    active_masks.append(formatted_band)
                elif not masked and formatted_band in active_masks:
                    active_masks.remove(formatted_band)

                new_mask_str = ", ".join(active_masks)
                cp.put(mask_path_bands, new_mask_str)

                if masked:
                    cp.put(mask_path_enable, True)
                else:
                    other_path = (
                        f'config/wan/rules2/{active_rule_uid}/modem/four_g_bands'
                        if raw_band.lower().startswith('n')
                        else f'config/wan/rules2/{active_rule_uid}/modem/five_g_bands_nsa'
                    )
                    other_raw = cp.get(other_path)
                    other_list = other_raw if isinstance(other_raw, list) else [x for x in str(other_raw or '').split(',') if x.strip()]
                    if not active_masks and not other_list:
                        cp.put(mask_path_enable, False)

                cp.log(f"Mission Control: Updated band mask to '{new_mask_str}'")
                self._send_json(200, {"success": True, "active_masks": new_mask_str})
            except Exception as e:
                cp.log(f"Mission Control Server: /api/band-mask error: {e}")
                self._send_json(500, {"success": False, "error": str(e)})

        # 2. System Reboot Endpoint
        elif '/api/reboot' in self.path:
            try:
                cp.log("Mission Control: Reboot command received via web API")
                self._send_json(200, {"success": True, "message": "Reboot initiated"})
                cp.reboot_device()
            except Exception as e:
                cp.log(f"Mission Control Server: /api/reboot error: {e}")
                self._send_json(500, {"success": False, "error": str(e)})

        # 3. Active Diagnostics: Speed Test Endpoint
        elif '/api/speedtest' in self.path or '/api/speed-test' in self.path:
            try:
                cp.log("Mission Control: Dispatching speed test to collector...")
                result = collector.run_speed_test()
                if result.get("success"):
                    self._send_json(200, result)
                else:
                    self._send_json(500, result)
            except Exception as e:
                cp.log(f"Mission Control Server: /api/speedtest error: {e}")
                self._send_json(500, {"success": False, "error": str(e)})

        # 4. Active Diagnostics: Ping Utility Endpoint
        elif '/api/ping' in self.path:
            try:
                payload = json.loads(body.decode('utf-8'))
                target_ip = payload.get('ip', '')
                try:
                    ping_count = max(1, min(20, int(payload.get('count', 4))))
                except (ValueError, TypeError):
                    ping_count = 4

                clean_ip = str(ipaddress.ip_address(target_ip))
                result = cp.ping_host(clean_ip, count=ping_count) or {}

                if result.get("num") is not None:
                    p_min = float(result.get("min") or 0.0)
                    p_max = float(result.get("max") or 0.0)
                    jitter_ms = round(p_max - p_min, 2)
                    self._send_json(200, {
                        "success": True,
                        "avg_ms": result.get("avg", 0),
                        "jitter_ms": jitter_ms,
                        "loss": result.get("loss", 100)
                    })
                else:
                    self._send_json(500, {"success": False, "error": "Ping failed to execute."})
            except ValueError:
                self._send_json(400, {"success": False, "error": "Invalid IP address format."})
            except Exception as e:
                cp.log(f"Mission Control Server: /api/ping error: {e}")
                self._send_json(500, {"success": False, "error": str(e)})

        else:
            cp.log(f"Mission Control: Unrecognized POST path: {self.path} returning 404")
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'{"error": "Endpoint not found"}')

    # --------------------------------------------------------
    # HTTP Utilities
    # --------------------------------------------------------
    def _send_json(self, status_code, data):
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode('utf-8'))

    def log_message(self, format, *args):
        pass