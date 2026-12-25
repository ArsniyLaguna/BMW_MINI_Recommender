from django import forms

ALGORITHMS = {
    "baseline": ("Baseline", "Популярность функций"),
    "content": ("Content-Based", "Сходство с вашими интересами"),
    "knn": ("KNN", "Выбор похожих пользователей"),
    "catboost": ("CatBoost", "Прогноз по машине и интересам"),
}
LABELS = {
    "acoustic_lock_confirmation_enabled": "Звуковое подтверждение включено",
    "alarm_system": "Сигнализация",
    "ambient_lighting": "Фоновая подсветка",
    "carplay_active": "Активный CarPlay",
    "comfort_close_active": "Комфортное закрытие",
    "comfort_open_active": "Комфортное открытие",
    "exterior_design_lights": "Декоративная подсветка кузова",
    "factory_active_sound_design": "Штатная система Active Sound Design",
    "front_parking_lights": "Передние габариты",
    "g_meter_idrive": "G-метр в iDrive",
    "halogen_or_xenon_headlights": "Галогеновые или ксеноновые фары",
    "heated_steering_wheel": "Обогрев руля",
    "inner_rear_parking_lights": "Внутренние задние габариты",
    "outer_rear_parking_lights": "Внешние задние габариты",
    "power_folding_mirrors": "Электроскладывание зеркал",
    "sport_display_engine_data": "Данные двигателя для спортиндикаторов",
    "sport_displays_active": "Спортиндикаторы включены",
    "tpms_temperature_sensors": "Датчики температуры шин",
    "welcome_lights": "Приветственное освещение",
    "model_i4": "Модель i4",
    "model_ix3": "Модель iX3",
    "nbtevo_x_or_y": "Версия NBTevo X или Y",
}


def label(code):
    return LABELS.get(code, code.replace("ecu_", "Блок ").replace("_", " ").upper())


class SelectionForm(forms.Form):
    car_key = forms.ChoiceField(label="Кузов и модель")
    year = forms.IntegerField(label="Год выпуска", widget=forms.NumberInput(
        attrs={"placeholder": "Например, 2021", "inputmode": "numeric"}))
    head_unit = forms.ChoiceField(label="Мультимедийный блок", required=False)
    algorithm = forms.ChoiceField(choices=[(k, v[0]) for k, v in ALGORITHMS.items()],
                                  initial="catboost")

    def __init__(self, models, categories, requirements, data=None, initial=None):
        super().__init__(data=data, initial=initial)
        self.models = models
        self.categories = categories
        self.fields["car_key"].choices = [("", "Выберите автомобиль")] + [
            (key, f"{key.replace(':', ' ')} · {row['name']}") for key, row in models.items()]
        for key, name in categories.items():
            self.fields[key] = forms.FloatField(
                label=name, min_value=0, max_value=1, initial=0.5,
                widget=forms.NumberInput(attrs={"type": "range", "step": "0.001"}))
        self.equipment = sorted(requirements["equipment_all"])
        self.fields["head_unit"].choices = [("", "Не знаю")] + [
            (k, label(k)) for k in sorted(requirements["head_units_any"])]
        for code in self.equipment:
            self.fields["eq_" + code] = forms.ChoiceField(
                label=label(code), required=False, choices=[("", "Не знаю"), ("1", "Есть"), ("0", "Нет")])
        if requirements["sa_codes_all"]:
            self.fields["sa_codes"] = forms.MultipleChoiceField(
                label="Подтверждённые SA-коды", required=False,
                choices=[(v, v) for v in sorted(requirements["sa_codes_all"])])
        for field in self.fields.values():
            field.widget.attrs["form"] = "rank"

    def clean(self):
        values = super().clean()
        model = self.models.get(values.get("car_key"))
        if model and "year" in values:
            low, high = model["year_from"], model["year_to"]
            if not low <= values["year"] <= high:
                self.add_error("year", f"Для этого кузова выберите год с {low} по {high}.")
        return values

    def payload(self):
        d = self.cleaned_data
        car = dict(car_key=d["car_key"], year=d["year"], head_unit=d["head_unit"] or None,
                   sa_codes=d.get("sa_codes") or None,
                   equipment={k: d["eq_" + k] == "1" for k in self.equipment if d["eq_" + k]})
        return car, {k: d[k] for k in self.categories}, d["algorithm"]
