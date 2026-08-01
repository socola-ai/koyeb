"""Add provider identity, account state, and OAuth account mappings.

Revision ID: 0002_auth_hardening
Revises: 0001_initial
Create Date: 2026-08-01
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0002_auth_hardening'
down_revision: Union[str, None] = '0001_initial'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('provider', sa.String(50), nullable=False, server_default='google'))
    op.add_column('users', sa.Column('providerUserId', sa.String(255), nullable=True))
    op.add_column('users', sa.Column('emailVerified', sa.Boolean(), nullable=False, server_default='false'))
    op.add_column('users', sa.Column('isActive', sa.Boolean(), nullable=False, server_default='true'))
    op.add_column('users', sa.Column('role', sa.String(20), nullable=False, server_default='USER'))
    op.create_index('ix_users_providerUserId', 'users', ['providerUserId'])

    op.create_table(
        'oauth_accounts',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('userId', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('provider', sa.String(50), nullable=False),
        sa.Column('providerUserId', sa.String(255), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('emailVerified', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('createdAt', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updatedAt', sa.DateTime(), server_default=sa.func.now()),
        sa.UniqueConstraint('provider', 'providerUserId', name='uq_oauth_provider_user'),
    )
    op.create_index('ix_oauth_accounts_providerUserId', 'oauth_accounts', ['providerUserId'])
    op.create_index('ix_oauth_accounts_email', 'oauth_accounts', ['email'])
    op.create_index('idx_oauth_account_user', 'oauth_accounts', ['userId'])


def downgrade() -> None:
    op.drop_index('idx_oauth_account_user', table_name='oauth_accounts')
    op.drop_index('ix_oauth_accounts_email', table_name='oauth_accounts')
    op.drop_index('ix_oauth_accounts_providerUserId', table_name='oauth_accounts')
    op.drop_table('oauth_accounts')
    op.drop_index('ix_users_providerUserId', table_name='users')
    op.drop_column('users', 'role')
    op.drop_column('users', 'isActive')
    op.drop_column('users', 'emailVerified')
    op.drop_column('users', 'providerUserId')
    op.drop_column('users', 'provider')
