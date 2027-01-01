"""The PDF worker must keep its launched browser process alive (Edge relaunch regression)."""
from tectum.audit import pdf_inbox


def test_edge_headless_launch_skips_compat_relaunch():
    args = pdf_inbox.launch_args('/opt/edge/msedge.exe', '/tmp/p', 'http://127.0.0.1:1', '/pdf/')
    assert '--headless=new' in args
    assert '--edge-skip-compat-layer-relaunch' in args
    assert '--user-data-dir=/tmp/p' in args
    assert args[-1] == 'http://127.0.0.1:1/pdf/'


def test_chromium_launch_keeps_common_flags_without_edge_flag():
    args = pdf_inbox.launch_args('/usr/bin/chromium', '/tmp/p', 'http://127.0.0.1:1', '/pdf/')
    assert '--headless=new' in args
    assert '--edge-skip-compat-layer-relaunch' not in args
    assert args[-1] == 'http://127.0.0.1:1/pdf/'
