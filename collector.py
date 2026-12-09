# collector.py
import cp
import tower_finder

# Global cache for latest metrics so the web server thread can read asynchronously
latest_metrics = {}


def _dms_to_decimal(dms_dict):
    """
    Safely converts an NCOS DMS dictionary (with string or numeric values)
    into decimal degrees without triggering str/int division TypeErrors.
    """
    if not isinstance(dms_dict, dict) or dms_dict.get('degree') is None:
        return None
    try:
        deg_str = str(dms_dict.get('degree')).strip()
        is_neg = deg_str.startswith('-') or float(deg_str) < 0
        deg_f = abs(float(deg_str))
        min_f = abs(float(dms_dict.get('minute') or 0.0))
        sec_f = abs(float(dms_dict.get('second') or 0.0))
        dd = deg_f + (min_f / 60.0) + (sec_f / 3600.0)
        return round(-dd if is_neg else dd, 6)
    except (ValueError, TypeError):
        return None


def _normalize_cell_id(raw_cell_id):
    """
    Normalizes CELL_ID into a decimal string for CSV lookup
    (handles '142738275', '142738275 (0x8820363)', '0x8820363', or '08820363').
    """
    if raw_cell_id in (None, '', 'Unknown', 'N/A'):
        return ''
    token = str(raw_cell_id).split()[0].strip()
    try:
        if token.lower().startswith('0x'):
            return str(int(token, 16))
        if not token.isdigit() and all(c in '0123456789abcdefABCDEF' for c in token):
            return str(int(token, 16))
    except ValueError:
        pass
    return token


def get_mission_control_metrics():
    """
    Passive Telemetry Polling: Reads NCOS status and diagnostics trees
    and packages them into the Mission Control telemetry payload.
    """
    global latest_metrics
    try:
        # 1. System & Identity (Custom 2 IS the Cradlepoint Name)
        ecm_info = cp.get('status/ecm') or {}
        ncm_state = str(ecm_info.get('state') or '').strip().lower()
        if not ncm_state and hasattr(cp, 'get_ncm_status'):
            ncm_state = str(cp.get_ncm_status() or '').strip().lower()

        raw_sync = str(ecm_info.get('sync') or '').strip()
        if ncm_state == 'connected':
            sync_status = raw_sync.capitalize() if raw_sync else 'Connected'
        else:
            sync_status = 'Not Connected'

        custom_2 = ecm_info.get('custom2') or ecm_info.get('custom_2')
        if not custom_2:
            custom_2 = cp.get('config/system/desc')
        if not custom_2:
            custom_2 = cp.get_name() or cp.get('config/system/system_id') or "Unassigned"

        mac_address = cp.get_mac(format_with_colons=True) or cp.get('status/product_info/mac0') or "Unknown MAC"

        # 2. Identify active WAN and diagnostics safely
        raw_primary = cp.get_wan_primary_device() or cp.get('status/wan/primary_device')
        primary_wan = raw_primary if raw_primary and str(raw_primary) != 'None' else 'mdm-0'

        diag = cp.get_wan_modem_diagnostics(primary_wan) or cp.get(f'status/wan/devices/{primary_wan}/diagnostics') or {}
        signal = cp.get_signal_strength(primary_wan) or {}
        signal_str = signal.get("signal_strength") or cp.get(f'status/wan/devices/{primary_wan}/status/signal_strength') or 0
        cell_id = diag.get("CELL_ID", "Unknown")

        # 3. Location, Azimuth & Connected Tower Bearing (Appdata first, then modem GPS fix)
        appdata_lat = cp.get_appdata('latitude')
        appdata_lon = cp.get_appdata('longitude')
        appdata_az = cp.get_appdata('antenna_azimuth')

        gps_fix = (
            cp.get(f'status/gps/devices/{primary_wan}/fix')
            or cp.get(f'status/wan/devices/{primary_wan}/status/gps/fix')
            or cp.get('status/gps/fix')
            or {}
        )

        if appdata_lat not in (None, '') and appdata_lon not in (None, ''):
            latitude = str(appdata_lat).strip()
            longitude = str(appdata_lon).strip()
        else:
            lat_val = _dms_to_decimal(gps_fix.get('latitude'))
            lon_val = _dms_to_decimal(gps_fix.get('longitude'))

            if lat_val is not None and lon_val is not None and (lat_val != 0.0 or lon_val != 0.0):
                latitude = f"{lat_val:.6f}"
                longitude = f"{lon_val:.6f}"
            else:
                latitude = 'N/A'
                longitude = 'N/A'

        if appdata_az not in (None, ''):
            azimuth = f"{appdata_az}° (Manual)"
        else:
            raw_azimuth = gps_fix.get('heading')
            azimuth = f"{raw_azimuth}°" if raw_azimuth not in (None, '', 'N/A') else 'N/A'

        # Compute connected serving tower bearing from resolved latitude/longitude and CELL_ID
        tower_bearing = "N/A"
        tower_bearing_deg = None
        norm_cid = _normalize_cell_id(cell_id)

        if latitude != 'N/A' and longitude != 'N/A' and norm_cid:
            matcher = (
                getattr(tower_finder, 'find_serving_and_strongest_towers', None)
                or getattr(tower_finder, 'find_serving_and_nearby_towers', None)
            )
            if matcher:
                matched_towers = matcher(
                    latitude,
                    longitude,
                    live_cell_id=norm_cid,
                    live_rsrp=signal.get("rsrp", diag.get("RSRP", "N/A")),
                    live_rsrq=signal.get("rsrq", diag.get("RSRQ", "N/A")),
                    live_band=signal.get("rf_band", diag.get("RFBAND", "N/A"))
                )
                serving = next((t for t in matched_towers if t.get("neighbor_type") == "Serving"), None)
                if serving and serving.get("bearing") is not None:
                    tower_bearing_deg = serving["bearing"]
                    tower_bearing = f"{serving['bearing']}° ({serving.get('direction', '')})".strip()

        # 4. Band Masking Status (Rules2 Dynamic Lookup)
        active_rule_uid = cp.get(f'status/wan/devices/{primary_wan}/info/config_id')
        if active_rule_uid:
            modem_config = cp.get(f'config/wan/rules2/{active_rule_uid}/modem') or {}
            is_mask_enabled = modem_config.get('band_mask_enable', False)
            if is_mask_enabled:
                b_5g = modem_config.get('five_g_bands_nsa') or ''
                b_4g = modem_config.get('four_g_bands') or ''
                combined = []
                if isinstance(b_5g, list):
                    combined.extend([str(x) for x in b_5g if x])
                elif isinstance(b_5g, str) and b_5g.strip():
                    combined.extend([x.strip() for x in b_5g.split(',') if x.strip()])
                if isinstance(b_4g, list):
                    combined.extend([str(x) for x in b_4g if x])
                elif isinstance(b_4g, str) and b_4g.strip():
                    combined.extend([x.strip() for x in b_4g.split(',') if x.strip()])
                band_masking_status = ", ".join(combined) if combined else "Enabled"
            else:
                band_masking_status = "Disabled"
        else:
            band_masking_status = "Unknown Profile"

        # 5. Network Services (DHCP Leases & OSPF)
        leases = cp.get('status/dhcpd/leases') or []
        first_hostname = "None"
        if isinstance(leases, list) and leases:
            for lease in leases:
                if isinstance(lease, dict) and lease.get('hostname'):
                    first_hostname = lease.get('hostname')
                    break
        elif isinstance(leases, dict) and leases:
            for k, v in leases.items():
                if isinstance(v, dict) and v.get('hostname'):
                    first_hostname = v.get('hostname')
                    break

        ospf_data = cp.get('status/ospf/show_ip_ospf_neighbor') or {}
        if isinstance(ospf_data, dict):
            neighbors = ospf_data.get('neighbors', [])
            ospf_neighbors = len(neighbors) if isinstance(neighbors, list) else (1 if neighbors else 0)
        elif isinstance(ospf_data, list):
            ospf_neighbors = len(ospf_data)
        else:
            ospf_neighbors = 0

        # 6. Build telemetry bundle
        payload = {
            "identity": {
                "cradlepoint_name": custom_2,
                "custom_2": custom_2,
                "mac_address": mac_address,
                "sync_status": sync_status
            },
            "carrier_network": {
                "carrier": diag.get("CARRID", "Scanning..."),
                "service_type": signal.get("service_type", diag.get("SRVC_TYPE", "Searching")),
                "cell_id": cell_id,
                "band_lte": signal.get("rf_band", diag.get("RFBAND", "N/A")),
                "band_5g": diag.get("NR5G_BAND", diag.get("5G_BAND", diag.get("RFBAND_5G", diag.get("ACTIVEAPN", "N/A"))))
            },
            "rf_quality": {
                "signal_strength_pct": signal_str,
                "rssi": signal.get("dbm", diag.get("DBM", "N/A")),
                "rsrp": signal.get("rsrp", diag.get("RSRP", "N/A")),
                "rsrp_5g": signal.get("rsrp_5g", diag.get("RSRP_5G", "N/A")),
                "sinr": signal.get("sinr", diag.get("SINR", "N/A")),
                "sinr_5g": signal.get("sinr_5g", diag.get("SINR_5G", "N/A")),
                "latitude": latitude,
                "longitude": longitude,
                "azimuth_degrees": azimuth,
                "tower_bearing": tower_bearing,
                "tower_bearing_deg": tower_bearing_deg
            },
            "policy": {
                "band_masking": band_masking_status
            },
            "network_services": {
                "hostname": first_hostname,
                "ospf_neighbors": ospf_neighbors
            }
        }

        latest_metrics = payload
        return payload

    except Exception as e:
        cp.log(f"Mission Control: Error collecting metrics: {e}")
        return latest_metrics or {}


def run_speed_test():
    """
    Active Diagnostic: Runs an on-demand throughput test and approximates jitter.
    """
    try:
        cp.log("Mission Control: Speedtest started - running ping test...")
        ping_result = cp.ping_host('8.8.8.8', count=4) or {}
        ping_min = float(ping_result.get('min') or 0.0)
        ping_max = float(ping_result.get('max') or 0.0)
        jitter_ms = round(ping_max - ping_min, 2)

        cp.log("Mission Control: Ping complete. Identifying WAN interface...")
        raw_primary = cp.get_wan_primary_device()
        primary_wan = raw_primary if raw_primary and str(raw_primary) != 'None' else 'mdm-0'
        net_dev = cp.get(f'status/wan/devices/{primary_wan}/status/net_dev') or 'rmnet501'

        cp.log(f"Mission Control: Launching Netperf on interface {net_dev}...")
        result = cp.speed_test(interface=net_dev, duration=5, direction='both') or {}

        cp.log("Mission Control: Netperf complete. Parsing results...")
        dl_bps = float(result.get('download_bps') or 0)
        ul_bps = float(result.get('upload_bps') or 0)

        dl_mbps = round(dl_bps / 1000000.0, 2) if dl_bps else 0.0
        ul_mbps = round(ul_bps / 1000000.0, 2) if ul_bps else 0.0
        ping_ms = result.get('latency_ms') or 0

        return {
            "success": True,
            "download_mbps": dl_mbps,
            "upload_mbps": ul_mbps,
            "latency_ms": ping_ms,
            "jitter_ms": jitter_ms
        }
    except Exception as e:
        cp.log(f"Mission Control: Speedtest error: {e}")
        return {
            "success": False,
            "error": str(e)
        }