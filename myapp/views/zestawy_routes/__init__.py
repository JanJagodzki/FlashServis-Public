from myapp.views.auto_sets import register_auto_sets

from .blueprint import zestawy_bp as zestawy_bp
from . import sets as sets
from . import print_views as print_views
from . import kp_overlay as kp_overlay
from . import kp_landscape as kp_landscape

register_auto_sets(zestawy_bp)
