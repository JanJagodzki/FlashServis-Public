from flask import abort, jsonify
from myapp.models import ServiceSet

def require_open_set(set_id):
    # Hold the row until commit: simultaneous archiving must serialize with adding.
    target = (
        ServiceSet.query.filter_by(id=set_id).populate_existing().with_for_update().first()
    )
    if target is None:
        response = jsonify(success=False, error="Zestaw nie istnieje.")
        response.status_code = 404
        abort(response)
    if target.is_complete:
        response = jsonify(
            success=False,
            error="Nie można dodać wpisu do zestawu w archiwum. Wybierz aktywny zestaw.",
        )
        response.status_code = 409
        abort(response)
    return target
