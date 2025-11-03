"""Create tenants and users tables - Core multi-tenant foundation

Revision ID: 001_create_tenants_and_users
Revises:
Create Date: 2025-11-03 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

# revision identifiers, used by Alembic.
revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create tenants table
    op.create_table(
        'tenants',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('slug', sa.String(100), unique=True, nullable=False),
        sa.Column('tier', sa.Enum('academic', 'startup', 'enterprise', name='tierenum'), nullable=False),
        sa.Column('subscription_status', sa.Enum('trial', 'active', 'past_due', 'cancelled', name='subscriptionstatusenum'), server_default='trial'),
        sa.Column('subscription_started_at', sa.DateTime(timezone=True)),
        sa.Column('subscription_ends_at', sa.DateTime(timezone=True)),
        sa.Column('monthly_budget', sa.DECIMAL(10, 2)),
        sa.Column('accuracy_requirement', sa.Integer, server_default='85'),
        sa.Column('sla_hours', sa.Integer, server_default='168'),
        sa.Column('max_concurrent_projects', sa.Integer, server_default='3'),
        sa.Column('billing_email', sa.String(255)),
        sa.Column('stripe_customer_id', sa.String(255)),
        sa.Column('settings', JSONB, server_default='{}'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.Column('deleted_at', sa.DateTime(timezone=True)),
        comment='Multi-tenant organizations with tier-based SLA and billing configuration'
    )

    # Create users table
    op.create_table(
        'users',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', UUID(as_uuid=True), nullable=True),
        sa.Column('email', sa.String(255), unique=True, nullable=False),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('role', sa.Enum('client_admin', 'client_user', 'annotator', 'reviewer', 'admin', name='userrole'), nullable=False),
        sa.Column('status', sa.Enum('active', 'inactive', 'suspended', name='userstatus'), server_default='active'),
        sa.Column('first_name', sa.String(100)),
        sa.Column('last_name', sa.String(100)),
        sa.Column('avatar_url', sa.String(500)),
        sa.Column('skills', JSONB, server_default='[]', comment='Annotator skills array'),
        sa.Column('clearance_level', sa.String(50)),
        sa.Column('hourly_rate', sa.DECIMAL(8, 2)),
        sa.Column('rating', sa.DECIMAL(3, 2), server_default='0'),
        sa.Column('tasks_completed', sa.Integer, server_default='0'),
        sa.Column('accuracy_score', sa.DECIMAL(5, 2), server_default='0'),
        sa.Column('email_verified_at', sa.DateTime(timezone=True)),
        sa.Column('last_login_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        comment='All user types: client admins, annotators, reviewers, and platform admins'
    )

    # Create indexes for tenants
    op.create_index('ix_tenants_slug', 'tenants', ['slug'])
    op.create_index('ix_tenants_tier', 'tenants', ['tier'])

    # Create indexes for users
    op.create_index('ix_users_email', 'users', ['email'])
    op.create_index('ix_users_tenant_role', 'users', ['tenant_id', 'role'])


def downgrade() -> None:
    # Drop indexes
    op.drop_index('ix_users_tenant_role', 'users')
    op.drop_index('ix_users_email', 'users')
    op.drop_index('ix_tenants_tier', 'tenants')
    op.drop_index('ix_tenants_slug', 'tenants')

    # Drop tables
    op.drop_table('users')
    op.drop_table('tenants')

    # Drop enums
    op.execute('DROP TYPE IF EXISTS userstatus')
    op.execute('DROP TYPE IF EXISTS userrole')
    op.execute('DROP TYPE IF EXISTS subscriptionstatusenum')
    op.execute('DROP TYPE IF EXISTS tierenum')
