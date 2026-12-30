"""Parsers by dataset_id. C2 adds an entry here when a dataset's parser is merged."""

from app.api.schemas import DatasetSource
from app.ingest.fixture import parse_fixture
from app.ingest.fortigate import parse_fortigate
from app.ingest.interface import Parser
from app.ingest.linux_auth import parse_linux_auth
from app.ingest.nf_v3 import parse_nf_v3
from app.ingest.otrf import parse_otrf
from app.ingest.precinct6 import parse_precinct6
from app.ingest.suricata import parse_suricata
from app.ingest.unsw_nb15 import parse_unsw_nb15
from app.ingest.wazuh import parse_wazuh
from app.ingest.web_access import parse_web_access

PARSERS: dict[DatasetSource, Parser] = {
    DatasetSource.FIXTURE: parse_fixture,
    DatasetSource.UNSW_NB15: parse_unsw_nb15,
    DatasetSource.NF_UNSW_NB15_V3: parse_nf_v3,
    DatasetSource.NF_CSE_CIC_IDS2018_V3: parse_nf_v3,
    DatasetSource.OTRF: parse_otrf,
    DatasetSource.PRECINCT6: parse_precinct6,
    DatasetSource.LINUX_AUTH: parse_linux_auth,
    DatasetSource.WEB_ACCESS: parse_web_access,
    DatasetSource.WINDOWS_EVENTS: parse_otrf,
    DatasetSource.WAZUH_ALERTS: parse_wazuh,
    DatasetSource.FORTIGATE: parse_fortigate,
    DatasetSource.SURICATA: parse_suricata,
}

DATASET_NAMES: dict[DatasetSource, str] = {
    DatasetSource.FIXTURE: "Synthetic fixture (JSON list of Events)",
    DatasetSource.PRECINCT6: "Precinct6 (WitFoo)",
    DatasetSource.UNSW_NB15: "UNSW-NB15",
    DatasetSource.CIC_IDS2017: "CIC-IDS2017",
    DatasetSource.LOGHUB_BGL: "Loghub BGL",
    DatasetSource.LOGHUB_THUNDERBIRD: "Loghub Thunderbird",
    DatasetSource.OTRF: "OTRF Security Datasets",
    DatasetSource.NF_UNSW_NB15_V3: "NF-UNSW-NB15-v3 (UQ NetFlow v3)",
    DatasetSource.NF_CSE_CIC_IDS2018_V3: "NF-CSE-CIC-IDS2018-v3 (UQ NetFlow v3)",
    DatasetSource.LINUX_AUTH: "Linux authentication log (auth.log, secure)",
    DatasetSource.WEB_ACCESS: "Web server access log (nginx, Apache)",
    DatasetSource.WINDOWS_EVENTS: "Windows event log (JSON lines: Security, Sysmon, PowerShell)",
    DatasetSource.WAZUH_ALERTS: "Wazuh alerts (alerts.json)",
    DatasetSource.FORTIGATE: "FortiGate firewall log (FortiOS key=value)",
    DatasetSource.SURICATA: "Suricata IDS log (eve.json)",
}
