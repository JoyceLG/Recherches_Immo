"""biens, recherches et appareils de confiance

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-11 17:00:27.293206
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


PROPERTY_STATUS = postgresql.ENUM(
    "nouveau", "a_consulter", "favori", "contacte", "visite", "offre", "ecarte",
    name="property_status",
)
# Types déjà présents (création explicite ci-dessous pour property_status).
_PROPERTY_TYPE = postgresql.ENUM(name="property_type", create_type=False)
_PROPERTY_STATUS = postgresql.ENUM(name="property_status", create_type=False)


def upgrade() -> None:
    PROPERTY_STATUS.create(op.get_bind(), checkfirst=True)
    op.create_table('geo_places',
    sa.Column('key', sa.String(length=160), nullable=False),
    sa.Column('found', sa.Boolean(), nullable=False),
    sa.Column('insee_code', sa.String(length=5), nullable=True),
    sa.Column('name', sa.String(length=120), nullable=True),
    sa.Column('postal_code', sa.String(length=5), nullable=True),
    sa.Column('lat', sa.Float(), nullable=True),
    sa.Column('lon', sa.Float(), nullable=True),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('key')
    )
    op.create_geospatial_table('properties',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('property_type', _PROPERTY_TYPE, nullable=False),
    sa.Column('title', sa.Text(), nullable=True),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('price', sa.Integer(), nullable=True),
    sa.Column('previous_price', sa.Integer(), nullable=True),
    sa.Column('living_area', sa.Numeric(precision=8, scale=2), nullable=True),
    sa.Column('land_area', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('rooms', sa.Integer(), nullable=True),
    sa.Column('bedrooms', sa.Integer(), nullable=True),
    sa.Column('city', sa.String(length=120), nullable=True),
    sa.Column('postal_code', sa.String(length=5), nullable=True),
    sa.Column('insee_code', sa.String(length=5), nullable=True),
    sa.Column('location', Geometry(geometry_type='POINT', srid=4326, dimension=2, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry'), nullable=True),
    sa.Column('lat', sa.Float(), nullable=True),
    sa.Column('lon', sa.Float(), nullable=True),
    sa.Column('dpe', sa.String(length=1), nullable=True),
    sa.Column('ges', sa.String(length=1), nullable=True),
    sa.Column('photos', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('attributes', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('status', _PROPERTY_STATUS, nullable=False),
    sa.Column('status_changed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status_changed_by', sa.Integer(), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('first_seen_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('price_changed_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['status_changed_by'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_geospatial_index('idx_properties_location', 'properties', ['location'], unique=False, postgresql_using='gist', postgresql_ops={})
    op.create_index(op.f('ix_properties_insee_code'), 'properties', ['insee_code'], unique=False)
    op.create_index(op.f('ix_properties_postal_code'), 'properties', ['postal_code'], unique=False)
    op.create_index(op.f('ix_properties_price'), 'properties', ['price'], unique=False)
    op.create_index(op.f('ix_properties_status'), 'properties', ['status'], unique=False)
    op.create_table('trusted_devices',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('label', sa.String(length=200), nullable=False),
    sa.Column('token_version', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('totp_verified_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash')
    )
    op.create_index(op.f('ix_trusted_devices_user_id'), 'trusted_devices', ['user_id'], unique=False)
    op.create_table('property_notes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('property_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_property_notes_property_id'), 'property_notes', ['property_id'], unique=False)
    op.create_table('property_prices',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('property_id', sa.Integer(), nullable=False),
    sa.Column('price', sa.Integer(), nullable=False),
    sa.Column('observed_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_property_prices_property_id'), 'property_prices', ['property_id'], unique=False)
    op.create_table('property_status_changes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('property_id', sa.Integer(), nullable=False),
    sa.Column('status', _PROPERTY_STATUS, nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('changed_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_property_status_changes_property_id'), 'property_status_changes', ['property_id'], unique=False)
    op.create_table('search_matches',
    sa.Column('search_id', sa.Integer(), nullable=False),
    sa.Column('property_id', sa.Integer(), nullable=False),
    sa.Column('to_check', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('first_matched_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_matched_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['search_id'], ['searches.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('search_id', 'property_id')
    )
    op.create_index(op.f('ix_search_matches_property_id'), 'search_matches', ['property_id'], unique=False)
    op.add_column('listings', sa.Column('property_id', sa.Integer(), nullable=True))
    op.add_column('listings', sa.Column('photo_hash', sa.String(length=16), nullable=True))
    op.add_column('listings', sa.Column('lat', sa.Float(), nullable=True))
    op.add_column('listings', sa.Column('lon', sa.Float(), nullable=True))
    op.add_column('listings', sa.Column('needs_processing', sa.Boolean(), server_default=sa.text('true'), nullable=False))
    op.create_index(op.f('ix_listings_needs_processing'), 'listings', ['needs_processing'], unique=False)
    op.create_index(op.f('ix_listings_property_id'), 'listings', ['property_id'], unique=False)
    op.create_foreign_key('fk_listings_property_id', 'listings', 'properties', ['property_id'], ['id'], ondelete='SET NULL')
    op.add_column('searches', sa.Column('needs_rematch', sa.Boolean(), server_default=sa.text('true'), nullable=False))
    op.create_index(op.f('ix_searches_needs_rematch'), 'searches', ['needs_rematch'], unique=False)
    # ### end Alembic commands ###


def downgrade() -> None:
    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_index(op.f('ix_searches_needs_rematch'), table_name='searches')
    op.drop_column('searches', 'needs_rematch')
    op.drop_constraint('fk_listings_property_id', 'listings', type_='foreignkey')
    op.drop_index(op.f('ix_listings_property_id'), table_name='listings')
    op.drop_index(op.f('ix_listings_needs_processing'), table_name='listings')
    op.drop_column('listings', 'needs_processing')
    op.drop_column('listings', 'photo_hash')
    op.drop_column('listings', 'lat')
    op.drop_column('listings', 'lon')
    op.drop_column('listings', 'property_id')
    op.drop_index(op.f('ix_search_matches_property_id'), table_name='search_matches')
    op.drop_table('search_matches')
    op.drop_index(op.f('ix_property_status_changes_property_id'), table_name='property_status_changes')
    op.drop_table('property_status_changes')
    op.drop_index(op.f('ix_property_prices_property_id'), table_name='property_prices')
    op.drop_table('property_prices')
    op.drop_index(op.f('ix_property_notes_property_id'), table_name='property_notes')
    op.drop_table('property_notes')
    op.drop_index(op.f('ix_trusted_devices_user_id'), table_name='trusted_devices')
    op.drop_table('trusted_devices')
    op.drop_index(op.f('ix_properties_status'), table_name='properties')
    op.drop_index(op.f('ix_properties_price'), table_name='properties')
    op.drop_index(op.f('ix_properties_postal_code'), table_name='properties')
    op.drop_index(op.f('ix_properties_insee_code'), table_name='properties')
    op.drop_geospatial_index('idx_properties_location', table_name='properties', postgresql_using='gist', column_name='location')
    op.drop_geospatial_table('properties')
    op.drop_table('geo_places')
    PROPERTY_STATUS.drop(op.get_bind(), checkfirst=True)
