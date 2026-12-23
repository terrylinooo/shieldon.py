"""The admin panel: the Shieldon panel's frontend and the API behind it, for ASGI and WSGI.

``PanelOptions`` sets it up; ``AsgiPanel`` and ``WsgiPanel`` serve it under
its path, with no framework dependency. ``Panel`` answers a plain
``PanelRequest`` for any other server.
"""

from shieldon.panel.asgi import AsgiPanel
from shieldon.panel.options import PanelOptions
from shieldon.panel.panel import Panel
from shieldon.panel.request import PanelRequest
from shieldon.panel.response import PanelResponse
from shieldon.panel.wsgi import WsgiPanel

__all__ = ["AsgiPanel", "Panel", "PanelOptions", "PanelRequest", "PanelResponse", "WsgiPanel"]
