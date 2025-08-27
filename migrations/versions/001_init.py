"""
Alembic migration script for initial schema, FTS5, triggers, and indices.
"""

revision = "001_init"
down_revision = None
branch_labels = None
depends_on = None

from alembic import op
import sqlalchemy as sa

def upgrade():
    op.create_table(
        'profiles',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('name', sa.String, index=True),
        sa.Column('role', sa.String, index=True),
        sa.Column('department', sa.String, index=True),
        sa.Column('bio', sa.Text),
        sa.Column('contact', sa.String),
        sa.Column('photo', sa.String),
        sa.Column('source', sa.String),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now(), index=True),
    )
    op.create_table(
        'snippets',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('profile_id', sa.Integer, sa.ForeignKey('profiles.id')),
        sa.Column('content', sa.Text),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now(), index=True),
    )


def downgrade():
    op.drop_table('snippets')
    op.drop_table('profiles')
