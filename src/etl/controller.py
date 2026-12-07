from model import ETLModel
from view import ETLView


class ETLController:
    def __init__(self):
        self.model = ETLModel()
        self.view = ETLView(self)
        self.refresh_references()
        self.view.show()

    def refresh_references(self):
        try:
            self.view.set_reference_data(self.model.reference_data())
        except Exception as exc:
            self.view.show_error(f"Не удалось загрузить справочники: {exc}")

    def run_etl(self):
        try:
            result = self.model.run_etl(self.view.selected_file(), self.view.upload_metadata())
            prefix = "Файл уже был в каталоге" if result["deduplicated"] else "Файл успешно загружен"
            warning = ""
            if result.get("capacity_level") == "warning":
                warning = "\nВнимание: использование хранилища превысило 8 ТиБ."
            elif result.get("capacity_level") == "critical":
                warning = "\nКритично: использование хранилища превысило 9,5 ТиБ."
            self.view.show_success(f"{prefix}. Asset ID: {result['asset_id']}{warning}")
        except Exception as exc:
            self.view.show_error(str(exc))

    def search(self):
        try:
            self.view.set_search_results(self.model.search(self.view.search_filters()))
        except Exception as exc:
            self.view.show_error(f"Ошибка поиска: {exc}")
