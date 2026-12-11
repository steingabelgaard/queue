import {AlertDialog} from "@web/core/confirmation_dialog/confirmation_dialog";
import {ExportDataDialog} from "@web/views/view_dialogs/export_data_dialog";
import {_t} from "@web/core/l10n/translation";
import {patch} from "@web/core/utils/patch";

patch(ExportDataDialog.prototype, {
    patchName: "base_export_async",
    setup() {
        super.setup();
        this.state.async = false;
    },
    onToggleExportAsync(value) {
        this.state.async = value;
    },
    async onClickExportButton() {
        if (!this.state.exportList.length) {
            return this.notification.add(
                _t("Please select fields to save export list..."),
                {
                    type: "danger",
                }
            );
        }
        this.state.disabled = true;
        try {
            const format = this.availableFormats[this.state.selectedFormat].tag;
            if (this.state.async) {
                await this._delayExport(
                    this.state.exportList,
                    this.isCompatible,
                    format
                );
            } else {
                await this.props.download(
                    this.state.exportList,
                    this.isCompatible,
                    format
                );
            }
        } finally {
            this.state.disabled = false;
        }
    },
    async _delayExport(fields, importCompatible, format) {
        const root = this.props.root;
        const exportedFields = fields.map((field) => ({
            name: field.name || field.id,
            label: field.label || field.string,
            store: field.store,
            type: field.field_type || field.type,
        }));
        if (importCompatible) {
            exportedFields.unshift({name: "id", label: _t("External ID")});
        }
        const params = {
            format,
            model: root.resModel,
            fields: exportedFields,
            ids:
                !root.isDomainSelected && root.selection.length > 0
                    ? root.selection.map((record) => record.resId)
                    : false,
            domain: root.domain,
            context: root.context,
            import_compat: importCompatible,
            user_ids: [this.env.services.user.userId],
        };
        await this.orm.call("delay.export", "delay_export", [
            {data: JSON.stringify(params)},
        ]);
        this.dialog.add(AlertDialog, {
            title: _t("Exported Files"),
            body: _t(
                "You will receive the export file by email as soon as it is finished."
            ),
        });
    },
});
