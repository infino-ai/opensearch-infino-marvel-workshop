"""HTTP session for the OpenSearch node.

The Docker node serves HTTPS with a self-signed demo certificate and needs the
admin password, so set OS_USER / OS_PASS. A plain local node needs neither.
"""
import os

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

S = requests.Session()
S.verify = False  # demo certificate is self-signed
if os.environ.get("OS_PASS"):
    S.auth = (os.environ.get("OS_USER", "admin"), os.environ["OS_PASS"])
