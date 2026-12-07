import { useTranslation } from "react-i18next";
import { Button } from "common/components/button2";
import { Cell } from "common/components/table2";
import { Unit } from "common/types";
import { ActionsPageProps } from "traceability/components/actions-page";
import { useActionColumns } from "traceability/hooks/action-columns";
import { useActionFilters } from "traceability/hooks/use-action-filters";
import { ActionIndustry, ActionQuery, ActionType } from "traceability/types";
import { formatUnitActionDecimal } from "traceability/utils/formatters";

const SOLID_BIOMASS_LOT_QUERY: Partial<ActionQuery> = {
  type: [ActionType.CONSUME],
};

export function useSolidBiomassLotsPage(): ActionsPageProps {
  const { t } = useTranslation();
  const columns = useActionColumns();
  const filters = useActionFilters();

  return {
    industry: ActionIndustry.SB,
    listTitle: t("Lots"),
    detailTitle: t("Lot de biomasse"),
    subpath: "lots",
    fixedQuery: SOLID_BIOMASS_LOT_QUERY,
    headerAction: (
      <Button asideX size="large" iconId="fr-icon-calendar-check-line">
        {t("Transmettre ma déclaration annuelle")}
      </Button>
    ),
    listActions: (
      <>
        <Button priority="secondary" iconId="fr-icon-upload-line">
          {t("Importer des lots")}
        </Button>
        <Button priority="secondary" iconId="fr-icon-add-line">
          {t("Créer un lot de biomasse")}
        </Button>
      </>
    ),
    filters: [
      filters.category,
      { ...filters.material, label: t("Combustible") },
    ],
    columns: [
      { header: t("Durabilité"), cell: () => <Cell text="-" /> },
      { ...columns.pos_id, header: t("N° de lot") },
      { ...columns.material, header: t("Combustible") },
      columns.quantity,
      {
        key: "shipping_distance",
        header: t("Distance"),
        cell: (action) => (
          <Cell
            text={action.shipping_distance?.toString() ?? "-"}
            sub={action.shipping_distance != null ? "km" : undefined}
          />
        ),
      },
    ],
    renderQuantityTotal: (count, total) =>
      t("{{count}} lots pour un total de {{total}}", {
        count,
        total: formatUnitActionDecimal(total ?? 0, Unit.kg),
      }),
  };
}
