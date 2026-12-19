from loguru import logger as log

from .FilterBase import FilterBase


class SourceFilterBase(FilterBase):
    TARGET_KEY = "source"
    TARGET_ROW_LABEL_KEY = "actions.source-filter-row.label"

    def _target_names(self):
        try:
            if self.backend.get_connected():
                return self.backend.get_inputs() or []
        except Exception:
            log.exception("Error loading source names")
        return []
