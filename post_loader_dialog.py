# Developer: TechCraft by Chano
# email: c.dacpano@psa.gov.ph
# GeoFASU_Mod - Postprocessing From Tablet Loader Module

import os
import re
import shutil
from qgis.PyQt import uic
from qgis.PyQt.QtCore import Qt, QCoreApplication, pyqtSignal
from qgis.PyQt.QtWidgets import QDialog
from qgis.core import QgsProject, QgsVectorLayer, QgsProviderRegistry

try:
    from .style import apply_modern_style, setup_dialog_logo, append_log_message
except (ImportError, ValueError):
    from style import apply_modern_style, setup_dialog_logo, append_log_message

FORM_CLASS, _ = uic.loadUiType(
    os.path.join(os.path.dirname(__file__), "post_loader_dialog.ui")
)

DEFAULT_DIR = r"C:\PSA-GIS\GeoFASU\Kalinga\Project files"


def list_subfolders(folder_path: str):
    """Returns a sorted list of subdirectory names inside folder_path."""
    if not folder_path or not os.path.isdir(folder_path):
        return []
    try:
        return sorted(
            d
            for d in os.listdir(folder_path)
            if os.path.isdir(os.path.join(folder_path, d))
        )
    except OSError:
        return []


def sanitize_layer_attributes(layer):
    """Ensures Selected_SSU and Update Codes values in the layer are strictly numeric."""
    if not layer or not layer.isValid():
        return
    f_sel = None
    f_uc = None
    for f in layer.fields():
        low = f.name().lower()
        if low in ("selected_ssu", "selected ssu", "selectedssu"):
            f_sel = f.name()
        elif low in ("update codes", "update_codes", "uc", "update code"):
            f_uc = f.name()
    if not f_sel and not f_uc:
        return

    sel_idx = layer.fields().indexOf(f_sel) if f_sel else -1
    uc_idx = layer.fields().indexOf(f_uc) if f_uc else -1
    is_int_sel = layer.fields().field(sel_idx).isNumeric() if sel_idx >= 0 else False
    is_int_uc = layer.fields().field(uc_idx).isNumeric() if uc_idx >= 0 else False

    updates = {}
    for feat in layer.getFeatures():
        f_updates = {}
        if sel_idx >= 0:
            raw = feat[sel_idx]
            if raw is not None and not (hasattr(raw, "isNull") and raw.isNull()):
                s = str(raw).strip()
                if any(c.isalpha() for c in s):
                    m = re.match(r"^([1-3])\b", s)
                    if m:
                        val = int(m.group(1)) if is_int_sel else m.group(1)
                    elif "sample" in s.lower() and "replacement" not in s.lower():
                        val = 1 if is_int_sel else "1"
                    elif "replacement" in s.lower() and "additional" not in s.lower():
                        val = 2 if is_int_sel else "2"
                    elif "additional" in s.lower():
                        val = 3 if is_int_sel else "3"
                    else:
                        val = None
                    if val is not None and str(val) != s:
                        f_updates[sel_idx] = val

        if uc_idx >= 0:
            raw = feat[uc_idx]
            if raw is not None and not (hasattr(raw, "isNull") and raw.isNull()):
                s = str(raw).strip()
                if any(c.isalpha() for c in s):
                    m = re.match(r"^([0-9])\b", s)
                    if m and int(m.group(1)) in (0, 1, 2, 3, 4, 5, 6, 8, 9):
                        val = int(m.group(1)) if is_int_uc else m.group(1)
                    else:
                        val = None
                    if val is not None and str(val) != s:
                        f_updates[uc_idx] = val

        if f_updates:
            updates[feat.id()] = f_updates

    if updates:
        try:
            if layer.isEditable():
                layer.commitChanges()
            layer.startEditing()
            for fid, attrs in updates.items():
                for aidx, aval in attrs.items():
                    layer.changeAttributeValue(fid, aidx, aval)
            layer.commitChanges()
            layer.dataProvider().changeAttributeValues(updates)
            layer.updateFields()
        except Exception:
            pass



class PostLoaderDialog(QDialog, FORM_CLASS):
    """Postprocessing Loader tab for browsing and loading From Tablet folders."""

    project_loaded = pyqtSignal()

    def __init__(self, iface=None, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setupUi(self)
        apply_modern_style(self)
        if hasattr(self, "iconLabel"):
            setup_dialog_logo(self)

        self.progressBar.setValue(0)
        self.loadButton.setEnabled(False)

        self.comboxFolder1.setPlaceholderText("-- Select Survey Folder --")
        self.comboxFolder2.setPlaceholderText("-- Select City/Municipality Folder --")
        self.comboxFolder3.setPlaceholderText("-- Select Tablet Project Folder --")

        # Signals
        self.fileWidget.fileChanged.connect(self.populate_folder1)
        self.comboxFolder1.currentIndexChanged.connect(self.on_folder1_changed)
        self.comboxFolder2.currentIndexChanged.connect(self.on_folder2_changed)
        self.comboxFolder3.currentIndexChanged.connect(self.on_folder3_changed)
        self.loadButton.clicked.connect(self.load_selected_folder)

        # Initialize with default directory
        self.fileWidget.setFilePath(DEFAULT_DIR)
        self.populate_folder1()

    def log(self, message: str, level: str = "INFO"):
        """Appends a line of text to the logs widget with level indicator."""
        if hasattr(self, "logsTextEdit") and self.logsTextEdit:
            append_log_message(self.logsTextEdit, message, level)

    def _base_dir(self) -> str:
        base_dir = self.fileWidget.filePath().strip() if hasattr(self, "fileWidget") else ""
        if not base_dir:
            base_dir = DEFAULT_DIR
        return base_dir

    def _from_tablet_dir(self) -> str:
        return os.path.join(self._base_dir(), "From Tablet")

    def _processing_dir(self) -> str:
        return os.path.join(self._base_dir(), "Processing")

    def populate_folder1(self):
        """Populates dropdown 1 with folders inside <default directory>/From Tablet."""
        self.comboxFolder1.blockSignals(True)
        self.comboxFolder2.blockSignals(True)
        self.comboxFolder3.blockSignals(True)

        self.comboxFolder1.clear()
        self.comboxFolder2.clear()
        self.comboxFolder3.clear()
        self.loadButton.setEnabled(False)

        folders = list_subfolders(self._from_tablet_dir())
        if folders:
            self.comboxFolder1.addItems(folders)
        self.comboxFolder1.setCurrentIndex(-1)
        self.comboxFolder2.setCurrentIndex(-1)
        self.comboxFolder3.setCurrentIndex(-1)

        self.comboxFolder1.blockSignals(False)
        self.comboxFolder2.blockSignals(False)
        self.comboxFolder3.blockSignals(False)

    def on_folder1_changed(self):
        """Populates dropdown 2 with folders inside the selected folder from dropdown 1."""
        self.comboxFolder2.blockSignals(True)
        self.comboxFolder3.blockSignals(True)

        self.comboxFolder2.clear()
        self.comboxFolder3.clear()
        self.loadButton.setEnabled(False)

        sel1 = self.comboxFolder1.currentText().strip()
        if sel1:
            target = os.path.join(self._from_tablet_dir(), sel1)
            folders = list_subfolders(target)
            if folders:
                self.comboxFolder2.addItems(folders)
        self.comboxFolder2.setCurrentIndex(-1)
        self.comboxFolder3.setCurrentIndex(-1)

        self.comboxFolder2.blockSignals(False)
        self.comboxFolder3.blockSignals(False)

    def on_folder2_changed(self):
        """Populates dropdown 3 with folders inside the selected folder from dropdown 2."""
        self.comboxFolder3.blockSignals(True)

        self.comboxFolder3.clear()
        self.loadButton.setEnabled(False)

        sel1 = self.comboxFolder1.currentText().strip()
        sel2 = self.comboxFolder2.currentText().strip()
        if sel1 and sel2:
            target = os.path.join(self._from_tablet_dir(), sel1, sel2)
            folders = list_subfolders(target)
            if folders:
                self.comboxFolder3.addItems(folders)
        self.comboxFolder3.setCurrentIndex(-1)

        self.comboxFolder3.blockSignals(False)

    def on_folder3_changed(self):
        """Updates Load button state when a folder is selected in dropdown 3."""
        sel3 = self.comboxFolder3.currentText().strip()
        self.loadButton.setEnabled(bool(sel3))

    def get_selected_folder_path(self) -> str:
        """Returns the full directory path resolved from all 3 dropdown selections."""
        sel1 = self.comboxFolder1.currentText().strip()
        sel2 = self.comboxFolder2.currentText().strip()
        sel3 = self.comboxFolder3.currentText().strip()
        if not (sel1 and sel2 and sel3):
            return ""
        return os.path.join(self._from_tablet_dir(), sel1, sel2, sel3)

    def _find_target_gpkgs(self, folder_path: str):
        """Finds (Selected SSU_Replicate_PSU.gpkg, Selected SSU_Ref.gpkg) in folder_path."""
        entries = sorted(os.listdir(folder_path))
        gpkg_files = [f for f in entries if f.lower().endswith(".gpkg")]

        sample_gpkg = None
        ref_gpkg = None
        for fname in gpkg_files:
            low = fname.lower()
            full = os.path.join(folder_path, fname)
            if low == "selected ssu_ref.gpkg" or low.endswith("_selected ssu_ref.gpkg"):
                ref_gpkg = full
            elif re.search(r"selected\s*ssu_(?!ref\b).+\.gpkg$", low):
                sample_gpkg = full
        return sample_gpkg, ref_gpkg

    def load_selected_folder(self):
        """Copies Selected SSU_Replicate_PSU and Selected SSU_Ref .gpkg into Processing and loads them."""
        folder_path = self.get_selected_folder_path()
        if not folder_path or not os.path.isdir(folder_path):
            self.log("Please select valid folders across all three dropdowns.", "WARNING")
            return

        sel1 = self.comboxFolder1.currentText().strip()
        sel2 = self.comboxFolder2.currentText().strip()
        sel3 = self.comboxFolder3.currentText().strip()

        self.logsTextEdit.clear()
        self.progressBar.setValue(10)
        self.loadButton.setEnabled(False)
        QCoreApplication.processEvents()

        try:
            sample_gpkg, ref_gpkg = self._find_target_gpkgs(folder_path)
            source_paths = []
            if sample_gpkg:
                source_paths.append(sample_gpkg)
            else:
                self.log("Selected SSU_<Replicate>_<PSU>.gpkg not found in folder.", "WARNING")
            if ref_gpkg:
                source_paths.append(ref_gpkg)
            else:
                self.log("Selected SSU_Ref.gpkg not found in folder.", "WARNING")

            if not source_paths:
                self.log(f"No target GeoPackage layers found in:\n  {folder_path}", "ERROR")
                self.progressBar.setValue(0)
                return

            # Ensure Processing folder exists inside the Reference Directory
            processing_root = self._processing_dir()
            if not os.path.isdir(processing_root):
                os.makedirs(processing_root, exist_ok=True)
                self.log(f"Created Processing folder:\n  {processing_root}", "INFO")

            dest_folder = os.path.join(processing_root, sel1, sel2, sel3)
            os.makedirs(dest_folder, exist_ok=True)

            # Clear project first so any open locks on previously loaded Processing files are released
            project = QgsProject.instance()
            project.clear()
            QCoreApplication.processEvents()

            # Copy only the target GeoPackages into Processing so From Tablet files remain untouched
            target_paths = []
            for src_path in source_paths:
                fname = os.path.basename(src_path)
                dest_path = os.path.join(dest_folder, fname)
                for sidecar_ext in ("-wal", "-shm"):
                    sidecar = dest_path + sidecar_ext
                    if os.path.exists(sidecar):
                        try:
                            os.remove(sidecar)
                        except OSError:
                            pass
                shutil.copy2(src_path, dest_path)
                target_paths.append(dest_path)
                self.log(f"Copied to Processing: {fname}", "INFO")

            self.progressBar.setValue(25)
            QCoreApplication.processEvents()

            loaded_layers = []
            total = len(target_paths)
            ogr_meta = QgsProviderRegistry.instance().providerMetadata("ogr")

            for idx, gpkg_path in enumerate(target_paths):
                sublayers = ogr_meta.querySublayers(gpkg_path)
                valid_subs = [
                    sub for sub in sublayers
                    if sub.name().lower() not in ("layer_styles", "sqlite_sequence")
                ]
                for sub in valid_subs:
                    display_name = (
                        os.path.splitext(os.path.basename(gpkg_path))[0]
                        if len(valid_subs) == 1
                        else sub.name()
                    )
                    lyr = QgsVectorLayer(sub.uri(), display_name, "ogr")
                    if lyr.isValid():
                        sanitize_layer_attributes(lyr)
                        project.addMapLayer(lyr)
                        loaded_layers.append(lyr)
                        self.log(f"Loaded layer: {display_name}", "INFO")
                    else:
                        self.log(f"Invalid layer: {display_name}", "WARNING")
                self.progressBar.setValue(int(25 + ((idx + 1) / total) * 75))
                QCoreApplication.processEvents()

            if loaded_layers:
                if loaded_layers[0].crs().isValid():
                    project.setCrs(loaded_layers[0].crs())
                if self.iface and hasattr(self.iface, "mapCanvas") and self.iface.mapCanvas():
                    canvas = self.iface.mapCanvas()
                    canvas.setExtent(loaded_layers[0].extent())
                    canvas.refresh()
                self.log(
                    f"Loaded {len(loaded_layers)} layer(s) from Processing folder:\n  {dest_folder}",
                    "SUCCESS",
                )
                self.project_loaded.emit()
            else:
                self.log("No valid layers could be loaded from the Processing folder.", "WARNING")
                self.progressBar.setValue(0)
        except Exception as e:
            self.log(f"Error loading tablet folder: {e}", "ERROR")
            self.progressBar.setValue(0)
        finally:
            self.loadButton.setEnabled(bool(self.comboxFolder3.currentText().strip()))

    def clear_logs(self):
        """Clears execution logs and resets progress bar."""
        if hasattr(self, "logsTextEdit") and self.logsTextEdit:
            self.logsTextEdit.clear()
        if hasattr(self, "progressBar") and self.progressBar:
            self.progressBar.setValue(0)

    def reset_fields(self):
        """Resets directory and cascading dropdowns to default state."""
        self.fileWidget.blockSignals(True)
        self.fileWidget.setFilePath(DEFAULT_DIR)
        self.fileWidget.blockSignals(False)
        self.populate_folder1()
        self.clear_logs()

