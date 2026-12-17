/** @odoo-module **/

import { registry } from "@web/core/registry";
import { download } from "@web/core/network/download";
import { formatFloat, formatInteger } from "@web/views/fields/formatters";

/**
 * A service (instead of a patch on PivotController) so the button works
 * whatever pivot controller class the view ends up using.
 */
export const sparkPivotPdfService = {
    dependencies: ["ui"],
    start(env, { ui }) {
        function fmt(model, value, measure) {
            if (value === undefined || value === null || value === false) {
                return "";
            }
            if (typeof value !== "number") {
                return String(value);
            }
            const field = ((model.metaData && model.metaData.fields) || {})[measure];
            if (field && field.type === "integer") {
                return formatInteger(value);
            }
            return formatFloat(value, { digits: [16, 2] });
        }

        function buildPayload(model, compEnv) {
            const table = model.getTable();
            const tMeasures = table.measures || [];
            const nCols = tMeasures.length;

            const headers = (table.headers || []).map((hrow) =>
                hrow.map((c) => ({
                    title: c.title || "",
                    colspan: c.width || 1,
                    rowspan: c.height || 1,
                }))
            );
            const measures = tMeasures.map((m) => m.title || m.measure || "");
            const rows = (table.rows || []).map((r) => ({
                title: r.title || "",
                indent: r.indent || 0,
                bold: r.isLeaf === false,
                values: (r.subGroupMeasurements || r.values || [])
                    .slice(0, nCols || undefined)
                    .map((v, i) =>
                        fmt(model, v.value, v.measure || (tMeasures[i] || {}).measure)
                    ),
            }));

            const facets = [];
            const searchModel = compEnv.searchModel;
            for (const facet of (searchModel && searchModel.facets) || []) {
                const values = (facet.values || [])
                    .map((v) => (typeof v === "string" ? v : v.string || v.label || ""))
                    .join(" / ");
                facets.push(facet.title ? `${facet.title}: ${values}` : values);
            }

            let title = "";
            try {
                title = compEnv.config.getDisplayName() || "";
            } catch (e) {
                title = "";
            }
            return { title: title || "Journal Items", facets, row_title: "", headers, measures, rows };
        }

        async function exportHtml(model, compEnv) {
            const payload = buildPayload(model, compEnv);
            ui.block();
            try {
                await download({
                    url: "/journal_pdf/preview",
                    data: { payload: JSON.stringify(payload) },
                });
            } finally {
                ui.unblock();
            }
        }

        async function exportPdf(model, compEnv) {
            const payload = buildPayload(model, compEnv);
            ui.block();
            try {
                await download({
                    url: "/journal_pdf/export",
                    data: { payload: JSON.stringify(payload) },
                });
            } finally {
                ui.unblock();
            }
        }
        return { exportPdf, exportHtml };
    },
};

registry.category("services").add("spark_pivot_pdf", sparkPivotPdfService);
