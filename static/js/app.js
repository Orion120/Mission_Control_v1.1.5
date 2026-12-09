// static/js/app.js

document.addEventListener('DOMContentLoaded', () => {
    // --- 0. Initialize App Metadata ---
    async function initAppMetadata() {
        try {
            const response = await fetch('/api/info');
            if (response.ok) {
                const data = await response.json();
                const versionBadge = document.querySelector('.app-version');
                if (versionBadge && data.app_version) {
                    versionBadge.textContent = `v${data.app_version.replace(/^v/, '')}`;
                }
            }
        } catch (error) {
            console.error('Failed to load app metadata:', error);
        }
    }
    initAppMetadata();

    // --- UI Elements ---
    const sidebar = document.getElementById('sidebar');
    const sidebarToggle = document.getElementById('sidebar-toggle');
    const toastContainer = document.getElementById('toast-container');
    const banner = document.getElementById('verification-banner');

    // --- Modal Elements ---
    const helpModal = document.getElementById('help-modal');
    const infoModal = document.getElementById('info-modal');
    const closeButtons = document.querySelectorAll('.close-modal');

    // --- Action Buttons ---
    const btnBandMask = document.getElementById('btn-band-mask');
    const btnSpeedTest = document.getElementById('btn-speed-test') || document.getElementById('btnSpeedTest');
    const btnCustomPing = document.getElementById('btn-custom-ping');
    const btnReboot = document.getElementById('btn-reboot');
    const btnRefreshNeighbors = document.getElementById('btn-refresh-neighbors');

    // Track whether we have run the initial neighbor/bearing scan once coordinates populate
    let initialNeighborScanDone = false;

    // --- Connection Status Management ---
    function setConnectionStatus(isConnected) {
        // 1. Header Title & Text Color
        const headerTitle = document.querySelector('.header-title');
        if (headerTitle) {
            if (isConnected) {
                headerTitle.textContent = 'MISSION CONTROL';
                headerTitle.classList.remove('disconnected');
                headerTitle.style.color = '';
            } else {
                headerTitle.textContent = 'Disconnected from MISSION CONTROL';
                headerTitle.classList.add('disconnected');
                headerTitle.style.color = '#ef4444';
            }
        }

        // 2. Connection Indicator Icon (if present in DOM)
        const indicator = document.getElementById('web-connection-indicator');
        if (indicator) {
            indicator.style.color = isConnected ? '#4ade80' : '#ef4444';
        }

        // 3. Metric Cards and Control Panel Boxes (Background & Border)
        const panelCards = document.querySelectorAll('.metric-card, .control-box, .control-panel-card');
        panelCards.forEach(card => {
            if (isConnected) {
                card.classList.remove('disconnected');
                card.style.backgroundColor = '';
                card.style.borderColor = '';
            } else {
                card.classList.add('disconnected');
                card.style.backgroundColor = 'rgba(239, 68, 68, 0.18)';
                card.style.borderColor = '#ef4444';
            }
        });

        // 4. Standalone Control Panel fallback (if layout wraps boxes without .control-box)
        const standalonePanels = document.querySelectorAll('.control-panel, .controls-panel');
        standalonePanels.forEach(panel => {
            if (!panel.querySelector('.control-box, .control-panel-card')) {
                if (isConnected) {
                    panel.classList.remove('disconnected');
                    panel.style.backgroundColor = '';
                    panel.style.borderColor = '';
                } else {
                    panel.classList.add('disconnected');
                    panel.style.backgroundColor = 'rgba(239, 68, 68, 0.18)';
                    panel.style.borderColor = '#ef4444';
                }
            }
        });
    }

    // --- 1. Sidebar & Modal Interactivity ---
    if (sidebarToggle && sidebar) {
        sidebarToggle.addEventListener('click', () => {
            sidebar.classList.toggle('collapsed');
        });
    }

    const btnHelpModal = document.getElementById('btn-help-modal') || document.getElementById('btn-help');
    if (btnHelpModal && helpModal) {
        btnHelpModal.addEventListener('click', async () => {
            try {
                const response = await fetch('/api/help');
                const text = await response.text();
                const helpText = document.getElementById('help-text') || document.getElementById('help-content');
                if (helpText) helpText.textContent = text;
                helpModal.style.display = 'block';
            } catch (error) {
                showToast('Failed to load documentation.', 'error');
            }
        });
    }

    const btnInfoModal = document.getElementById('btn-info-modal') || document.getElementById('btn-device-info');
    if (btnInfoModal && infoModal) {
        btnInfoModal.addEventListener('click', async () => {
            try {
                const response = await fetch('/api/info');
                const data = await response.json();
                const list = document.getElementById('info-list') || document.getElementById('info-content');
                if (list) {
                    list.innerHTML = `
                        <li><strong>Model:</strong> ${data.model || data.router_model || 'Unknown'}</li>
                        <li><strong>Serial:</strong> ${data.serial_number || 'Unknown'}</li>
                        <li><strong>MAC Address:</strong> ${data.mac_address || 'Unknown'}</li>
                        <li><strong>Firmware:</strong> ${data.firmware || data.firmware_version || 'Unknown'}</li>
                        <li><strong>App Version:</strong> ${data.app_version || 'Unknown'}</li>
                    `;
                }
                infoModal.style.display = 'block';
            } catch (error) {
                showToast('Failed to load device info.', 'error');
            }
        });
    }

    closeButtons.forEach(btn => {
        btn.addEventListener('click', function() {
            this.closest('.modal').style.display = 'none';
        });
    });

    window.addEventListener('click', (e) => {
        if (e.target.classList.contains('modal')) {
            e.target.style.display = 'none';
        }
    });

    // --- 2. Toast Notifications ---
    function showToast(message, type = 'success') {
        if (!toastContainer) return;
        const toast = document.createElement('div');
        toast.className = `toast ${type}`;
        toast.textContent = message;
        toastContainer.appendChild(toast);

        setTimeout(() => toast.classList.add('show'), 10);
        setTimeout(() => {
            toast.classList.remove('show');
            setTimeout(() => toast.remove(), 300);
        }, 4000);
    }

    // --- 3. Telemetry Polling Loop (1.5 seconds) ---
    async function pollStatus() {
        try {
            const response = await fetch('/api/status');
            if (response.ok) {
                const data = await response.json();
                setConnectionStatus(true);
                updateDashboard(data);
            } else {
                setConnectionStatus(false);
            }
        } catch (error) {
            console.error('Polling error:', error);
            setConnectionStatus(false);
        } finally {
            setTimeout(pollStatus, 1500);
        }
    }

    function updateDashboard(data) {
        if (!data || !data.identity) return;

        // Identity
        const elDeviceName = document.getElementById('device-identity');
        if (elDeviceName) elDeviceName.textContent = data.identity.cradlepoint_name || "Unassigned";

        // Header Coordinates from data.rf_quality
        const elHeaderLat = document.getElementById('header-latitude');
        const elHeaderLon = document.getElementById('header-longitude');
        const latVal = data.rf_quality?.latitude ?? 'N/A';
        const lonVal = data.rf_quality?.longitude ?? 'N/A';
        if (elHeaderLat) elHeaderLat.textContent = latVal;
        if (elHeaderLon) elHeaderLon.textContent = lonVal;

        // Trigger initial Tower Bearing & Nearest Cell Sites lookup directly from data.rf_quality
        if (!initialNeighborScanDone && latVal !== 'N/A' && lonVal !== 'N/A') {
            initialNeighborScanDone = true;
            fetchNearbyTowers(false, latVal, lonVal);
        }

        const elDeviceMac = document.getElementById('device-mac');
        if (elDeviceMac) elDeviceMac.textContent = data.identity.mac_address || "Unknown";

        // NCM Sync Status
        const syncEl = document.getElementById('device-sync');
        const rawSync = (data.identity.sync_status || '').trim();
        const isNcmConnected = ['ready', 'synced', 'connected'].includes(rawSync.toLowerCase());

        if (syncEl) {
            if (isNcmConnected) {
                syncEl.textContent = rawSync;
                syncEl.className = 'status-green';
                syncEl.style.color = '#4ade80';
            } else {
                syncEl.textContent = 'Not Connected';
                syncEl.className = 'status-red';
                syncEl.style.color = '#ef4444';
            }
        }

        // Carrier & Bands
        const elCarrier = document.getElementById('metric-carrier');
        if (elCarrier) elCarrier.textContent = data.carrier_network?.carrier || "N/A";

        const elService = document.getElementById('metric-service');
        if (elService) elService.textContent = data.carrier_network?.service_type || "N/A";

        const elLte = document.getElementById('metric-lte') || document.getElementById('metric-lte-band');
        if (elLte) elLte.textContent = data.carrier_network?.band_lte || "N/A";

        const el5g = document.getElementById('metric-5g') || document.getElementById('metric-5g-band');
        if (el5g) el5g.textContent = data.carrier_network?.band_5g || "N/A";

        // Antenna, Profile & Network
        const elCellId = document.getElementById('metric-cellid');
        if (elCellId) elCellId.textContent = data.carrier_network?.cell_id || "Unknown";

        // Update Tower Bearing directly if backend included it in data.rf_quality
        const elTowerBearing = document.getElementById('metric-tower-bearing');
        if (elTowerBearing && data.rf_quality?.tower_bearing && data.rf_quality.tower_bearing !== 'N/A') {
            const tbDeg = data.rf_quality.tower_bearing_deg;
            if (tbDeg !== null && tbDeg !== undefined) {
                elTowerBearing.innerHTML = `<i class="fa fa-arrow-up" style="transform: rotate(${tbDeg}deg); color: #10b981; margin-right: 5px; display: inline-block;"></i>${data.rf_quality.tower_bearing}`;
            } else {
                elTowerBearing.textContent = data.rf_quality.tower_bearing;
            }
        }

        const elHostname = document.getElementById('metric-hostname');
        if (elHostname) elHostname.textContent = data.network_services?.hostname || 'None';

        const elOspf = document.getElementById('metric-ospf');
        if (elOspf) elOspf.textContent = data.network_services?.ospf_neighbors !== undefined ? data.network_services.ospf_neighbors : '0';

        // Band Masking Status Logic
        const maskStr = data.policy?.band_masking;
        const maskStatusEl = document.getElementById('metric-mask-status');
        const bandMaskEl = document.getElementById('metric-band-mask');
        const activeMaskedMonitor = document.getElementById('active-masked-bands');

        if (!maskStr || maskStr === 'No masked bands' || maskStr === 'Disabled' || maskStr === 'Unknown Profile') {
            if (maskStatusEl) {
                maskStatusEl.textContent = 'Disabled';
                maskStatusEl.className = 'status-badge status-red';
            }
            if (bandMaskEl) bandMaskEl.textContent = 'None';
            if (activeMaskedMonitor) activeMaskedMonitor.textContent = 'None';
        } else {
            if (maskStatusEl) {
                maskStatusEl.textContent = 'Enabled';
                maskStatusEl.className = 'status-badge status-green';
            }
            if (bandMaskEl) bandMaskEl.textContent = maskStr;
            if (activeMaskedMonitor) activeMaskedMonitor.textContent = maskStr;
        }

        // RF Quality Indicators
        const elSignal = document.getElementById('metric-signal');
        if (elSignal) elSignal.textContent = `${data.rf_quality?.signal_strength_pct || 0}%`;

        const elRssi = document.getElementById('metric-rssi');
        if (elRssi) elRssi.textContent = (data.rf_quality?.rssi !== 'N/A' && data.rf_quality?.rssi !== undefined) ? `${data.rf_quality.rssi} dBm` : 'N/A';

        const rsrpEl = document.getElementById('metric-rsrp');
        const sinrEl = document.getElementById('metric-sinr');
        const rsrp5gEl = document.getElementById('metric-rsrp-5g');
        const sinr5gEl = document.getElementById('metric-sinr-5g');

        if (rsrpEl) rsrpEl.textContent = (data.rf_quality?.rsrp !== 'N/A' && data.rf_quality?.rsrp !== undefined) ? `${data.rf_quality.rsrp} dBm` : 'N/A';
        if (sinrEl) sinrEl.textContent = (data.rf_quality?.sinr !== 'N/A' && data.rf_quality?.sinr !== undefined) ? `${data.rf_quality.sinr} dB` : 'N/A';
        if (rsrp5gEl) rsrp5gEl.textContent = (data.rf_quality?.rsrp_5g !== 'N/A' && data.rf_quality?.rsrp_5g !== undefined) ? `${data.rf_quality.rsrp_5g} dBm` : 'N/A';
        if (sinr5gEl) sinr5gEl.textContent = (data.rf_quality?.sinr_5g !== 'N/A' && data.rf_quality?.sinr_5g !== undefined) ? `${data.rf_quality.sinr_5g} dB` : 'N/A';

        const rsrpVal = parseFloat(data.rf_quality?.rsrp);
        const sinrVal = parseFloat(data.rf_quality?.sinr);
        const rsrp5gVal = parseFloat(data.rf_quality?.rsrp_5g);
        const sinr5gVal = parseFloat(data.rf_quality?.sinr_5g);

        const applyColor = (el, val, greenThresh, amberThresh) => {
            if (!el) return;
            el.className = 'status-badge';
            if (!isNaN(val)) {
                if (val >= greenThresh) el.classList.add('status-green');
                else if (val >= amberThresh) el.classList.add('status-amber');
                else el.classList.add('status-red');
            }
        };

        applyColor(rsrpEl, rsrpVal, -90, -105);
        applyColor(sinrEl, sinrVal, 12, 5);
        applyColor(rsrp5gEl, rsrp5gVal, -90, -105);
        applyColor(sinr5gEl, sinr5gVal, 12, 5);

        if (banner) {
            if (!isNaN(rsrpVal) && rsrpVal >= -105 && !isNaN(sinrVal) && sinrVal >= 5) {
                banner.className = 'status-banner pass';
                banner.textContent = 'DEPLOYMENT VERIFICATION: [PASS - READY FOR SIGN-OFF]';
            } else {
                banner.className = 'status-banner pending';
                banner.textContent = 'DEPLOYMENT VERIFICATION: [PENDING SIGNAL LOCK]';
            }
        }
    }

    // --- 4. System Actions (POST Requests) ---

    // Band Masking Handler
    if (btnBandMask) {
        btnBandMask.addEventListener('click', async () => {
            const bandSelect = document.getElementById('band-select');
            const band = bandSelect ? bandSelect.value.trim() : '';
            if (!band) {
                showToast('Please select a band first.', 'error');
                return;
            }

            const maskAction = document.querySelector('input[name="mask-action"]:checked');
            const masked = maskAction ? (maskAction.value === "true" || maskAction.value === "on") : false;

            btnBandMask.disabled = true;
            btnBandMask.textContent = 'Updating...';

            try {
                const response = await fetch('/api/band-mask', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ band: band, masked: masked })
                });
                const result = await response.json();

                if (response.ok && result.success) {
                    const actionLabel = masked ? 'applied to' : 'removed from';
                    showToast(`Mask ${actionLabel} band ${band}.`, 'success');
                } else {
                    showToast(`Error: ${result.error || 'Failed to update band mask.'}`, 'error');
                }
            } catch (error) {
                showToast('Network error while updating band mask.', 'error');
            } finally {
                btnBandMask.disabled = false;
                btnBandMask.textContent = 'Update Profile';
            }
        });
    }

    // Speedtest Handler (Latency restored, Jitter moved to Ping)
    if (btnSpeedTest) {
        btnSpeedTest.addEventListener('click', async () => {
            btnSpeedTest.disabled = true;
            btnSpeedTest.textContent = 'Running Test (10s)...';

            try {
                let response = await fetch('/api/speedtest', { method: 'POST' });
                if (!response.ok && response.status === 404) {
                    response = await fetch('/api/speed-test', { method: 'POST' });
                }
                const result = await response.json();

                if (result.success) {
                    const down = result.download_mbps !== undefined ? result.download_mbps : (result.results?.download !== undefined ? result.results.download : (result.download || '0.0'));
                    const up = result.upload_mbps !== undefined ? result.upload_mbps : (result.results?.upload !== undefined ? result.results.upload : (result.upload || '0.0'));
                    const latency = result.latency_ms !== undefined ? result.latency_ms : (result.results?.latency !== undefined ? result.results.latency : (result.latency || result.ping || '--'));
                    const timestamp = new Date().toLocaleTimeString();

                    const container = document.getElementById('speed-test-results');
                    if (container) {
                        const placeholder = container.querySelector('.log-placeholder');
                        if (placeholder) placeholder.remove();

                        const entry = document.createElement('div');
                        entry.style.cssText = 'padding: 0.4rem 0.6rem; background: #1e293b; border-radius: 4px; font-size: 0.8rem; line-height: 1.4; border-left: 3px solid #38bdf8;';
                        entry.innerHTML = `<span style="color: #38bdf8; font-weight: 600;">[${timestamp}]</span> Down: <strong>${down}</strong> Mbps | Up: <strong>${up}</strong> Mbps | Latency: <strong>${latency}</strong> ms`;
                        container.prepend(entry);
                    }

                    showToast('Speedtest completed successfully.', 'success');
                } else {
                    showToast(`Speed test failed: ${result.error || 'Unknown error'}`, 'error');
                }
            } catch (error) {
                console.error('Speed test error:', error);
                showToast('Network error during speed test.', 'error');
            } finally {
                btnSpeedTest.disabled = false;
                btnSpeedTest.textContent = 'Run Throughput Test';
            }
        });
    }

    // Ping Handler (Sanitized IP + Count input, Jitter metrics included)
    if (btnCustomPing) {
        btnCustomPing.addEventListener('click', async () => {
            const ipInput = document.getElementById('ping-ip');
            const countInput = document.getElementById('ping-count');
            const targetIp = ipInput ? ipInput.value.trim() : '';

            // Validate IPv4 format
            if (ipInput && !ipInput.checkValidity()) {
                showToast('Please enter a valid IPv4 address.', 'error');
                return;
            }

            // Sanitize Ping Packet Count (default 4, bounded between 1 and 20)
            let pingCount = 4;
            if (countInput) {
                if (!countInput.checkValidity()) {
                    showToast('Please enter a valid ping count (1–20).', 'error');
                    return;
                }
                const parsedCount = parseInt(countInput.value.trim(), 10);
                if (isNaN(parsedCount) || parsedCount < 1 || parsedCount > 20) {
                    showToast('Ping count must be an integer between 1 and 20.', 'error');
                    return;
                }
                pingCount = parsedCount;
            }

            btnCustomPing.disabled = true;
            btnCustomPing.textContent = `Pinging (${pingCount})...`;

            try {
                const response = await fetch('/api/ping', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ ip: targetIp, count: pingCount })
                });
                const result = await response.json();

                if (result.success) {
                    const avg = (result.avg_ms !== undefined && result.avg_ms !== null) ? result.avg_ms : '--';
                    const jitter = (result.jitter_ms !== undefined && result.jitter_ms !== null) ? result.jitter_ms : '--';
                    const loss = (result.loss !== undefined && result.loss !== null) ? result.loss : '--';
                    const timestamp = new Date().toLocaleTimeString();

                    const container = document.getElementById('ping-custom-results');
                    if (container) {
                        const placeholder = container.querySelector('.log-placeholder');
                        if (placeholder) placeholder.remove();

                        const entry = document.createElement('div');
                        entry.style.cssText = 'padding: 0.4rem 0.6rem; background: #1e293b; border-radius: 4px; font-size: 0.8rem; line-height: 1.4; border-left: 3px solid #38bdf8;';
                        entry.innerHTML = `<span style="color: #38bdf8; font-weight: 600;">[${timestamp}]</span> Target: <strong>${targetIp}</strong> (${pingCount} pkts) | Avg: <strong>${avg}</strong> ms | Jitter: <strong>${jitter}</strong> ms | Loss: <strong>${loss}%</strong>`;
                        container.prepend(entry);
                    }

                    showToast(`Ping to ${targetIp} complete.`, 'success');
                } else {
                    showToast(`Ping failed: ${result.error || 'Host unreachable'}`, 'error');
                }
            } catch (error) {
                console.error('Ping error:', error);
                showToast('Network error during ping.', 'error');
            } finally {
                btnCustomPing.disabled = false;
                btnCustomPing.textContent = 'Run Ping';
            }
        });
    }

    // Reboot Handler
    if (btnReboot) {
        btnReboot.addEventListener('click', async () => {
            if (!confirm('WARNING: This will reboot the router and drop all WAN/LAN connections. Proceed?')) {
                return;
            }

            btnReboot.disabled = true;
            btnReboot.textContent = 'Rebooting...';

            try {
                const response = await fetch('/api/reboot', { method: 'POST' });
                const result = await response.json();

                if (result.success) {
                    showToast('Reboot initiated. Connection will be lost.', 'success');
                } else {
                    showToast(`Reboot failed: ${result.error}`, 'error');
                    btnReboot.disabled = false;
                    btnReboot.textContent = 'Reboot Router';
                }
            } catch (error) {
                showToast('Network error while requesting reboot.', 'error');
                btnReboot.disabled = false;
                btnReboot.textContent = 'Reboot Router';
            }
        });
    }

    // --- 5. Cell Tower Monitoring & Connected Tower Bearing ---
    function formatCellIdWithHex(rawCellId) {
        if (!rawCellId || rawCellId === 'Unknown' || rawCellId === 'N/A') return 'Unknown';
        const strVal = String(rawCellId).trim();
        if (strVal.includes('(0x')) return strVal;
        const decNum = parseInt(strVal, 10);
        if (!isNaN(decNum)) {
            const hexStr = decNum.toString(16).toUpperCase().padStart(8, '0');
            return `${decNum} (0x${hexStr})`;
        }
        return strVal;
    }

    async function fetchNearbyTowers(isManual = false, overrideLat = null, overrideLon = null) {
        const container = document.getElementById('tower-table-body');
        const elTowerBearing = document.getElementById('metric-tower-bearing');

        const latText = overrideLat || document.getElementById('header-latitude')?.textContent.trim();
        const lonText = overrideLon || document.getElementById('header-longitude')?.textContent.trim();

        if (!latText || latText === 'N/A' || !lonText || lonText === 'N/A') {
            if (container) {
                container.innerHTML = '<div style="text-align: center; padding: 10px; color: #64748b; font-size: 0.85rem;">Awaiting header Latitude & Longitude...</div>';
            }
            if (elTowerBearing) elTowerBearing.textContent = 'N/A';
            return;
        }

        if (isManual && btnRefreshNeighbors) {
            btnRefreshNeighbors.disabled = true;
            btnRefreshNeighbors.innerHTML = '<i class="fa fa-spinner fa-spin"></i> Scanning...';
        }

        try {
            const query = `?lat=${encodeURIComponent(latText)}&lon=${encodeURIComponent(lonText)}`;
            let response = await fetch(`/api/live-neighbors${query}`);
            if (!response.ok && response.status === 404) {
                response = await fetch(`/api/towers${query}`);
            }

            if (!response.ok) {
                if (container) {
                    container.innerHTML = '<div style="text-align: center; padding: 10px; color: #ef4444; font-size: 0.85rem;">Backend Error. Check Router Logs.</div>';
                }
                if (elTowerBearing) elTowerBearing.textContent = 'N/A';
                return;
            }

            const towers = await response.json();

            // Update "Tower Bearing" under Cell ID in the Antenna & Network block
            if (elTowerBearing) {
                const rawActiveCellId = document.getElementById('metric-cellid')?.textContent.split()[0].trim();
                const servingTower = Array.isArray(towers)
                    ? (towers.find(t => t.neighbor_type === 'Serving') ||
                       towers.find(t => rawActiveCellId && String(t.cell_id).trim() === rawActiveCellId))
                    : null;

                if (servingTower && servingTower.bearing !== undefined && servingTower.bearing !== null) {
                    elTowerBearing.innerHTML = `<i class="fa fa-arrow-up" style="transform: rotate(${servingTower.bearing}deg); color: #10b981; margin-right: 5px; display: inline-block;"></i>${servingTower.bearing}° (${servingTower.direction || ''})`;
                } else if (!elTowerBearing.textContent || elTowerBearing.textContent === 'N/A') {
                    elTowerBearing.textContent = 'N/A';
                }
            }

            if (!container) return;

            if (!towers || towers.length === 0) {
                container.innerHTML = '<div style="text-align: center; padding: 10px; color: #64748b; font-size: 0.85rem;">Awaiting coordinates / No towers within 35 miles.</div>';
                return;
            }

            // Render matched Cell IDs with Cell ID + Hex as primary header
            container.innerHTML = towers.map((t, index) => {
                const isServing = t.neighbor_type === 'Serving';
                const roleBadge = isServing
                    ? '<span style="background: rgba(56, 189, 248, 0.15); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.4); padding: 1px 5px; border-radius: 4px; font-size: 0.7rem; margin-left: 6px;">SERVING</span>'
                    : (t.neighbor_type ? '<span style="background: rgba(148, 163, 184, 0.15); color: #94a3b8; border: 1px solid rgba(148, 163, 184, 0.3); padding: 1px 5px; border-radius: 4px; font-size: 0.7rem; margin-left: 6px;">NEARBY</span>' : '');

                const formattedCellId = formatCellIdWithHex(t.cell_id);
                const bandLabel = t.band || 'LTE/5G';
                const pciPart = t.pci && t.pci !== 'N/A' ? ` · PCI ${t.pci}` : '';
                const earfcnPart = t.earfcn && t.earfcn !== 'N/A' ? ` · EARFCN ${t.earfcn}` : '';

                return `
                    <div style="padding: 0.75rem 0; ${index !== towers.length - 1 ? 'border-bottom: 1px solid #334155;' : ''}">
                        
                        <!-- Row 1: Cell ID (with Hex) & Distance -->
                        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
                            <div>
                                <strong style="color: #38bdf8;">Cell ID: ${formattedCellId}</strong>
                                ${roleBadge}
                            </div>
                            <div style="font-weight: bold; color: #cbd5e1;">${t.distance_mi} mi</div>
                        </div>
                        
                        <!-- Row 2: Band / PCI / EARFCN & Lat/Lon -->
                        <div style="display: flex; justify-content: space-between; align-items: center; font-size: 0.85rem; color: #94a3b8; margin-bottom: 4px;">
                            <div>${bandLabel}${pciPart}${earfcnPart}</div>
                            <div>Lat: ${t.lat}, Lon: ${t.lon}</div>
                        </div>
                        
                        <!-- Row 3: Bearings -->
                        <div style="display: flex; justify-content: space-between; align-items: center; font-size: 0.85rem;">
                            <span style="color: #f8fafc;">
                                <i class="fa fa-location-arrow" style="color: #475569; margin-right: 4px;"></i>
                                Sector Faces: <strong style="color: #cbd5e1;">${t.sector_azimuth}°</strong>
                            </span>
                            <span style="color: #10b981;">
                                <i class="fa fa-arrow-up" style="transform: rotate(${t.bearing}deg); margin-right: 4px; display: inline-block;"></i>
                                Bearing: <strong>${t.bearing}°</strong> (${t.direction})
                            </span>
                        </div>
                        
                    </div>
                `;
            }).join('');
        } catch (error) {
            console.error("Tower fetch failed:", error);
        } finally {
            if (isManual && btnRefreshNeighbors) {
                btnRefreshNeighbors.disabled = false;
                btnRefreshNeighbors.innerHTML = '<i class="fa fa-sync-alt"></i> Scan';
            }
        }
    }

    if (btnRefreshNeighbors) {
        btnRefreshNeighbors.addEventListener('click', () => fetchNearbyTowers(true));
    }

    // Call once on page load and poll every 10 seconds
    fetchNearbyTowers(false);
    setInterval(() => fetchNearbyTowers(false), 10000);

    // Start Telemetry Polling Loop (1.5s)
    pollStatus();
});