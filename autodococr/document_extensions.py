"""Document-specific fields; passport/PSM OCR quality still needs a real dataset."""

PASSPORT = {
    'last_name': 'Фамилия', 'first_name': 'Имя', 'middle_name': 'Отчество',
    'sex': 'Пол', 'birth_date': 'Дата рождения', 'birth_place': 'Место рождения',
    'series': 'Серия', 'number': 'Номер', 'issued_by': 'Кем выдан',
    'issue_date': 'Дата выдачи', 'subdivision_code': 'Код подразделения',
    'registration_address': 'Адрес регистрации',
}

PSM = {
    'passport_number': 'Номер документа', 'issue_date': 'Дата выдачи',
    'make_model': 'Наименование и марка машины', 'manufacturer': 'Предприятие-изготовитель',
    'manufacturer_address': 'Адрес предприятия-изготовителя',
    'conformity_number': 'Номер сертификата соответствия',
    'conformity_date': 'Дата сертификата соответствия',
    'conformity_issuer': 'Кем выдан сертификат соответствия',
    'inspection_number': 'Номер акта гостехосмотра', 'inspection_date': 'Дата акта гостехосмотра',
    'manufacture_year': 'Год выпуска', 'machine_number': 'Заводской № машины (рамы)',
    'engine_number': 'Двигатель №', 'gearbox_number': 'Коробка передач №',
    'driving_axles_number': 'Основной ведущий мост (мосты) №', 'body_color': 'Цвет машины',
    'propulsion_type': 'Вид движителя', 'power_full': 'Мощность двигателя, кВт (л. с.)',
    'curb_mass_kg': 'Конструкционная масса', 'maximum_speed': 'Максимальная конструктивная скорость, км/ч',
    'dimensions': 'Габаритные размеры, мм', 'owner_name': 'Наименование собственника',
    'owner_address': 'Адрес собственника', 'certificate_series': 'Серия свидетельства о регистрации',
    'certificate_number': 'Номер свидетельства о регистрации', 'registration_number': 'Регистрационный знак',
    'registration_date': 'Дата регистрации', 'registration_issuer': 'Выдано государственной инспекцией гостехнадзора',
    'deregistration_date': 'Дата снятия с учета', 'new_owner_name': 'Наименование (фио) нового владельца',
    'new_owner_address': 'Адрес нового владельца', 'sale_date': 'Дата продажи (передачи)',
    'old_owner_name': 'Наименование (фио) владельца', 'old_owner_address': 'Адрес владельца',
}

VEHICLE_EXTRA = {
    'issue_date': 'Дата выдачи', 'issued_by': 'Кем выдан', 'issuer_address': 'Адрес организации, выдавшей паспорт',
    'owner_name': 'Наименование (ф. и. о.) собственника', 'owner_address': 'Адрес собственника ТС',
    'sale_date': 'Дата продажи (передачи)', 'registration_date': 'Дата регистрации',
    'certificate_series': 'Серия свидетельства о регистрации ТС',
    'certificate_number': 'Номер свидетельства о регистрации ТС',
    'manufacturer': 'Изготовитель', 'manufacturer_address': 'Адрес изготовителя',
    'customs_declaration': 'Номер таможенной декларации', 'type_approval_issuer': 'Кем выдано одобрение',
    'type_approval_date': 'Дата одобрения типа ТС', 'export_country': 'Страна вывоза ТС',
    'ownership_document': 'Документ на право собственности',
}
EPTS_EXTRA = {
    'extract_date': 'Дата формирования выписки', 'modification': 'Модификация',
    'color_shade': 'Оттенок цвета в соответствии со спецификацией организации-изготовителя ТС (шасси)',
    'wheel_formula': 'Колесная формула/ведущие колеса', 'fuel_type': 'Вид топлива',
    'safety_document': 'Документ, подтверждающий соответствие обязательным требованиям безопасности',
    'emergency_device_number': 'Сведения об идентификационном номере устройства вызова экстренных оперативных служб',
    'issuer_information': 'Иная информация организации, оформившей электронный паспорт',
    'base_passport_number': 'Номер паспорта базового ТС (шасси)',
    'valid_territory': 'Территория, где применяется статус «Действующий»',
    'other_restrictions': 'Ограничения (обременения) за исключением таможенных ограничений',
    'seats': 'Количество мест для сидения', 'passenger_capacity': 'Пассажировместимость',
    'customs_restrictions': 'Таможенные ограничения', 'subtype': 'Подтип (ЭПТС или ЭПСМ)',
}

EXTRA_LABELS = {'pts': VEHICLE_EXTRA, 'epts': {**VEHICLE_EXTRA, **EPTS_EXTRA},
                'sts': {k: v for k, v in VEHICLE_EXTRA.items() if k in
                        {'issue_date', 'issued_by', 'owner_name', 'owner_address', 'certificate_series', 'certificate_number'}},
                'psm': PSM, 'passport': PASSPORT}
