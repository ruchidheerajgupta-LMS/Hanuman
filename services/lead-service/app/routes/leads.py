import hmac
import re

from flask import Blueprint, request, jsonify, current_app
from app.database import db
from app.limiter import limiter
from app.models import Lead
from app.email_utils import notify_audit_booking

leads_bp = Blueprint('leads', __name__, url_prefix='/api/leads')

EMAIL_RE = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')


def _require_admin():
    """Verify X-Admin-Key header using constant-time comparison. Fails closed if unset."""
    expected = current_app.config.get('ADMIN_API_KEY') or ''
    provided = request.headers.get('X-Admin-Key') or ''
    if not expected or not hmac.compare_digest(provided, expected):
        return jsonify({'success': False, 'error': 'Not authorized'}), 401
    return None


@leads_bp.route('/audit-booking', methods=['POST'])
@limiter.limit('10 per minute')
def book_audit():
    """Submit a compliance audit booking from the marketing site."""
    data = request.get_json(silent=True) or {}

    name = (data.get('name') or '').strip()
    email = (data.get('email') or '').strip()
    rto_name = (data.get('rto_name') or '').strip()

    errors = []
    if not name:
        errors.append('Name is required')
    if not email or not EMAIL_RE.match(email):
        errors.append('Valid email is required')
    if not rto_name:
        errors.append('RTO name is required')

    if errors:
        return jsonify({'success': False, 'errors': errors}), 400

    lead = Lead(
        name=name[:255],
        email=email[:255],
        rto_name=rto_name[:255],
        student_count=(data.get('student_count') or 'Under 50')[:30],
        pain_point=(data.get('pain_point') or 'AVETMISS exports and errors')[:255],
        source=(data.get('source') or 'website')[:50],
        ip_address=(request.headers.get('X-Real-IP', request.remote_addr) or '')[:45],
        user_agent=request.headers.get('User-Agent', '')[:500],
        utm_source=(data.get('utm_source') or '')[:100] or None,
        utm_medium=(data.get('utm_medium') or '')[:100] or None,
        utm_campaign=(data.get('utm_campaign') or '')[:100] or None,
    )
    db.session.add(lead)
    db.session.commit()

    # Best-effort: confirm to the prospect and notify the sales inbox.
    # Never let an email failure break the booking.
    try:
        notify_audit_booking(lead)
    except Exception:
        pass

    return jsonify({
        'success': True,
        'message': 'Audit booking received! Check your email for confirmation.',
        'data': {'id': lead.id},
    }), 201


@leads_bp.route('', methods=['GET'])
def list_leads():
    """List all leads (admin endpoint — requires X-Admin-Key)."""
    auth_err = _require_admin()
    if auth_err:
        return auth_err

    try:
        page = max(1, int(request.args.get('page', 1)))
        per_page = min(100, max(1, int(request.args.get('per_page', 20))))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'error': 'Invalid pagination parameters'}), 400
    status_filter = request.args.get('status')

    query = Lead.query
    if status_filter:
        query = query.filter_by(status=status_filter)

    paginated = query.order_by(Lead.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return jsonify({
        'success': True,
        'data': [l.to_dict() for l in paginated.items],
        'meta': {
            'page': page,
            'per_page': per_page,
            'total': paginated.total,
            'pages': paginated.pages,
        },
    })


@leads_bp.route('/<int:lead_id>', methods=['GET'])
def get_lead(lead_id):
    auth_err = _require_admin()
    if auth_err:
        return auth_err

    lead = Lead.query.get(lead_id)
    if not lead:
        return jsonify({'success': False, 'error': 'Lead not found'}), 404
    return jsonify({'success': True, 'data': lead.to_dict()})


@leads_bp.route('/<int:lead_id>/status', methods=['PUT'])
def update_lead_status(lead_id):
    """Update lead status (admin endpoint — requires X-Admin-Key)."""
    auth_err = _require_admin()
    if auth_err:
        return auth_err

    lead = Lead.query.get(lead_id)
    if not lead:
        return jsonify({'success': False, 'error': 'Lead not found'}), 404

    data = request.get_json(silent=True) or {}
    new_status = data.get('status')
    valid = {'new', 'contacted', 'qualified', 'converted', 'lost'}
    if new_status not in valid:
        return jsonify({'success': False, 'error': f'Invalid status. Must be one of: {", ".join(sorted(valid))}'}), 400

    lead.status = new_status
    lead.notes = data.get('notes', lead.notes)
    db.session.commit()

    return jsonify({'success': True, 'data': lead.to_dict()})
