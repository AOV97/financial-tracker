from datetime import date as today_date
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from .db import (
    insert_transaction, get_transaction, update_transaction, delete_transaction,
    get_recent_transactions, get_transactions, get_monthly_summary, get_available_months
)
from . import CATEGORIES

bp = Blueprint('main', __name__)


def current_month():
    return today_date.today().strftime('%Y-%m')


def format_month_label(ym):
    """Convert YYYY-MM to 'Month YYYY' for display."""
    from datetime import datetime
    return datetime.strptime(ym, '%Y-%m').strftime('%B %Y')


@bp.route('/')
def index():
    month = current_month()
    summary_rows = get_monthly_summary(month)
    total = sum(r['total'] for r in summary_rows)
    summary = {r['category']: r['total'] for r in summary_rows}
    recent = get_recent_transactions(10)
    return render_template(
        'index.html',
        month_label=format_month_label(month),
        summary=summary,
        total=total,
        recent=recent
    )


@bp.route('/add', methods=['GET', 'POST'])
def add():
    if request.method == 'POST':
        date = request.form.get('date', '').strip()
        name = request.form.get('name', '').strip()
        category = request.form.get('category', '').strip()
        amount_str = request.form.get('amount', '').strip()
        notes = request.form.get('notes', '').strip()

        errors = []
        if not date:
            errors.append('Date is required.')
        if not name:
            errors.append('Establishment name is required.')
        if category not in CATEGORIES:
            errors.append('Please select a valid category.')
        try:
            amount = float(amount_str)
            if amount == 0:
                errors.append('Amount cannot be zero. Use a negative amount for a refund.')
        except ValueError:
            errors.append('Amount must be a valid number.')

        if errors:
            for e in errors:
                flash(e, 'error')
            return render_template('add.html', form=request.form)

        insert_transaction(date, name, category, amount, notes)
        flash('Transaction saved.', 'success')
        return redirect(url_for('main.index'))

    return render_template('add.html', form={'date': today_date.today().isoformat()})


@bp.route('/history')
def history():
    month = request.args.get('month', '')
    category = request.args.get('category', '')
    transactions = get_transactions(month or None, category or None)
    total = sum(t['amount'] for t in transactions)
    months = get_available_months()
    month_labels = {m: format_month_label(m) for m in months}
    return render_template(
        'history.html',
        transactions=transactions,
        total=total,
        months=months,
        month_labels=month_labels,
        selected_month=month,
        selected_category=category
    )


@bp.route('/edit/<int:tx_id>', methods=['GET', 'POST'])
def edit(tx_id):
    tx = get_transaction(tx_id)
    if tx is None:
        flash('Transaction not found.', 'error')
        return redirect(url_for('main.history'))

    if request.method == 'POST':
        date = request.form.get('date', '').strip()
        name = request.form.get('name', '').strip()
        category = request.form.get('category', '').strip()
        amount_str = request.form.get('amount', '').strip()
        notes = request.form.get('notes', '').strip()

        errors = []
        if not date:
            errors.append('Date is required.')
        if not name:
            errors.append('Establishment name is required.')
        if category not in CATEGORIES:
            errors.append('Please select a valid category.')
        try:
            amount = float(amount_str)
            if amount == 0:
                errors.append('Amount cannot be zero. Use a negative amount for a refund.')
        except ValueError:
            errors.append('Amount must be a valid number.')

        if errors:
            for e in errors:
                flash(e, 'error')
            return render_template('edit.html', form=request.form, tx_id=tx_id)

        update_transaction(tx_id, date, name, category, amount, notes)
        flash('Transaction updated.', 'success')
        return redirect(url_for('main.history'))

    return render_template('edit.html', form=dict(tx), tx_id=tx_id)


@bp.route('/delete/<int:tx_id>', methods=['POST'])
def delete(tx_id):
    delete_transaction(tx_id)
    flash('Transaction deleted.', 'success')
    return redirect(url_for('main.history'))
