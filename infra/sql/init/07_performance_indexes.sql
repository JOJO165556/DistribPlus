-- ==============================================================================
-- 07_performance_indexes.sql
-- Index complémentaires pour les requêtes analytiques et l'orchestration
-- ==============================================================================

-- Ventes : filtres statut + période et agrégats par produit
CREATE INDEX IF NOT EXISTS idx_fait_ventes_statut_date
    ON dwh.fait_ventes (statut, date_sk);
CREATE INDEX IF NOT EXISTS idx_fait_ventes_produit_statut
    ON dwh.fait_ventes (produit_sk, statut)
    INCLUDE (quantite, montant_ht, marge, cout_unitaire);

-- Mouvements : rapprochement des commandes en attente et calcul du cumul
CREATE INDEX IF NOT EXISTS idx_fait_mvt_ref_type
    ON dwh.fait_mouvement_stock (ref_document, type_mvt);
CREATE INDEX IF NOT EXISTS idx_fait_mvt_produit_date
    ON dwh.fait_mouvement_stock (produit_sk, date_sk);

-- Stock quotidien : lecture de la dernière date par produit et entrepôt
CREATE INDEX IF NOT EXISTS idx_fait_stock_produit_entrepot_date
    ON dwh.fait_stock_jour (produit_sk, entrepot_sk, date_sk DESC);

-- Audit : suivi des lots par source et des rejets par règle
CREATE INDEX IF NOT EXISTS idx_lot_import_source_debut
    ON audit.lot_import (source, debut DESC);

-- Staging : ingestion et rapprochement des commandes B2B en attente
CREATE INDEX IF NOT EXISTS idx_staging_caisse_lot ON staging.caisse_raw (lot_id);
CREATE INDEX IF NOT EXISTS idx_staging_b2b_lot ON staging.b2b_raw (lot_id);
DROP INDEX IF EXISTS staging.idx_staging_b2b_pending;
CREATE INDEX IF NOT EXISTS idx_staging_b2b_pending
    ON staging.b2b_raw (order_id, sku)
    WHERE upper(trim(status)) = 'PENDING';
CREATE INDEX IF NOT EXISTS idx_staging_stock_lot ON staging.stock_raw (lot_id);
