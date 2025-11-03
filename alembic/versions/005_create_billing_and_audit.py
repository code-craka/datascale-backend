"""Create invoicing and audit logging tables

Revision ID: 005_create_billing_and_audit
Revises: 004_create_quality_and_queue
Create Date: 2025-11-03 11:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB, INET

# revision identifiers, used by Alembic.
revision = '005'
down_revision = '004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Create invoices and audit_logs tables for billing and compliance tracking.
    """

    # Create invoices table
    op.create_table(
        'invoices',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('tenant_id', UUID(as_uuid=True), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('invoice_number', sa.String(50), unique=True, nullable=False, comment='Unique invoice identifier (e.g., INV-2025-001)'),
        sa.Column('subtotal', sa.DECIMAL(10, 2), nullable=False, comment='Total before tax'),
        sa.Column('tax', sa.DECIMAL(10, 2), nullable=False, server_default='0.00', comment='Tax amount'),
        sa.Column('total', sa.DECIMAL(10, 2), nullable=False, comment='Final total including tax'),
        sa.Column(
            'status',
            sa.Enum('pending', 'paid', 'failed', 'refunded', 'cancelled', name='invoicestatus'),
            server_default='pending',
            nullable=False
        ),
        sa.Column('stripe_invoice_id', sa.String(255), nullable=True, comment='Stripe invoice ID for payment tracking'),
        sa.Column('stripe_payment_intent_id', sa.String(255), nullable=True),
        sa.Column('paid_at', sa.DateTime(timezone=True), nullable=True, comment='Timestamp when invoice was paid'),
        sa.Column('billing_period_start', sa.Date, nullable=False, comment='Start of billing period'),
        sa.Column('billing_period_end', sa.Date, nullable=False, comment='End of billing period'),
        sa.Column('line_items', JSONB, server_default='[]', nullable=False, comment='Itemized charges: [{description, quantity, unit_price, total}]'),
        sa.Column('payment_method', sa.String(50), comment='credit_card, bank_transfer, etc.'),
        sa.Column('due_date', sa.Date, comment='Payment due date'),
        sa.Column('notes', sa.Text, nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        comment='Billing and invoicing for tenant task completion charges'
    )

    # Create audit_logs table for compliance and security
    op.create_table(
        'audit_logs',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('tenant_id', UUID(as_uuid=True), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=True),
        sa.Column('user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('action', sa.String(100), nullable=False, comment='Action performed: CREATE, UPDATE, DELETE, LOGIN, etc.'),
        sa.Column('resource_type', sa.String(100), nullable=True, comment='Type of resource: project, task, annotation, etc.'),
        sa.Column('resource_id', UUID(as_uuid=True), nullable=True, comment='ID of affected resource'),
        sa.Column('old_values', JSONB, nullable=True, comment='Previous state before change'),
        sa.Column('new_values', JSONB, nullable=True, comment='New state after change'),
        sa.Column('metadata', JSONB, nullable=True, comment='Additional context: request headers, query params, etc.'),
        sa.Column('ip_address', INET, nullable=True, comment='Client IP address'),
        sa.Column('user_agent', sa.Text, nullable=True, comment='Browser user agent string'),
        sa.Column('status', sa.String(50), comment='success, failure, error'),
        sa.Column('error_message', sa.Text, nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False, index=True),
        comment='Complete audit trail for security, compliance, and debugging'
    )

    # Indexes for invoices
    op.create_index('idx_invoices_tenant_id', 'invoices', ['tenant_id'])
    op.create_index('idx_invoices_status', 'invoices', ['status'])
    op.create_index('idx_invoices_invoice_number', 'invoices', ['invoice_number'])
    op.create_index('idx_invoices_billing_period', 'invoices', ['billing_period_start', 'billing_period_end'])
    op.create_index('idx_invoices_stripe_id', 'invoices', ['stripe_invoice_id'])
    op.create_index('idx_invoices_tenant_status', 'invoices', ['tenant_id', 'status'])

    # Indexes for audit_logs (optimized for compliance queries)
    op.create_index('idx_audit_logs_tenant_created', 'audit_logs', ['tenant_id', sa.text('created_at DESC')])
    op.create_index('idx_audit_logs_user_created', 'audit_logs', ['user_id', sa.text('created_at DESC')])
    op.create_index('idx_audit_logs_resource', 'audit_logs', ['resource_type', 'resource_id'])
    op.create_index('idx_audit_logs_action', 'audit_logs', ['action'])
    op.create_index('idx_audit_logs_created_at', 'audit_logs', [sa.text('created_at DESC')])

    # GIN index for metadata JSONB queries
    op.create_index(
        'idx_audit_logs_metadata_gin',
        'audit_logs',
        ['metadata'],
        postgresql_using='gin'
    )

    # Add table comment about partitioning for large-scale deployments
    op.execute("""
        COMMENT ON TABLE audit_logs IS
        'Complete audit trail for security, compliance, and debugging.
         RECOMMENDATION: For production deployments with >10M records, consider partitioning by created_at (monthly or quarterly).'
    """)


def downgrade() -> None:
    # Drop indexes first
    op.drop_index('idx_audit_logs_metadata_gin', table_name='audit_logs')
    op.drop_index('idx_audit_logs_created_at', table_name='audit_logs')
    op.drop_index('idx_audit_logs_action', table_name='audit_logs')
    op.drop_index('idx_audit_logs_resource', table_name='audit_logs')
    op.drop_index('idx_audit_logs_user_created', table_name='audit_logs')
    op.drop_index('idx_audit_logs_tenant_created', table_name='audit_logs')

    op.drop_index('idx_invoices_tenant_status', table_name='invoices')
    op.drop_index('idx_invoices_stripe_id', table_name='invoices')
    op.drop_index('idx_invoices_billing_period', table_name='invoices')
    op.drop_index('idx_invoices_invoice_number', table_name='invoices')
    op.drop_index('idx_invoices_status', table_name='invoices')
    op.drop_index('idx_invoices_tenant_id', table_name='invoices')

    # Drop tables
    op.drop_table('audit_logs')
    op.drop_table('invoices')

    # Drop custom enums
    op.execute('DROP TYPE IF EXISTS invoicestatus')
