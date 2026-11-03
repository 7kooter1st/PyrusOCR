# Field mapping

Source: supplied form 1538150. IDs are examples; runtime resolution uses codes and names.

## pts

| OCR field | Pyrus code | Pyrus label | Example ID |
|---|---|---|---|
| passport_number |  | Номер ПТС/ЭПТС | 321 |
| vin_pin | VehiclePassportVIN | ИДЕНТИФИКАЦИОННЫЙ НОМЕР (VIN) / ЗАВОДСКОЙ НОМЕР МАШИНЫ (РАМЫ) | 314 |
| chassis_number | VehiclePassportChassisNumber | ШАССИ (РАМА) № | 315 |
| make | VehiclePassportMark | МАРКА | 316 |
| model |  | МОДЕЛЬ ТС | 388 |
| vehicle_type | VehiclePassportModel | Наименование (ТИП ТС) | 290 |
| body_number | VehiclePassportBodyworkNumber | КУЗОВ (КАБИНА, ПРИЦЕП) №: | 318 |
| manufacture_year | VehiclePassportManufactureYear | ГОД ИЗГОТОВЛЕНИЯ ТС | 319 |
| category | VehiclePassportCategory | Категория ТС(Док.) | 292 |
| max_permissible_mass_kg | VehiclePassportMaximumWeight | Максимальная масса | 320 |
| environmental_class | VehiclePassportEnvironmentalClass | ПТС: Экологический класс | 322 |
| customs_declaration | VehiclePassportDeclarationNumber | ПТС: Номер таможенной декларации | 323 |
| body_color | VehiclePassportColor | ПТС: Цвет кузова | 326 |
| engine_make_type | VehiclePassportEngine | ПТС: Двигатель | 327 |
| engine_displacement_cm3 | VehiclePassportCylindersVolume | ПТС: Рабочий объем двигателя | 328 |
| curb_mass_kg | VehiclePassportWeight | ПТС: Масса транспортного средства | 331 |
| manufacturer | VehiclePassportManufacturer | ПТС: Изготовитель | 332 |
| manufacturer_address | VehiclePassportManufacturerAddress | ПТС: Адрес изготовителя | 342 |
| owner_name | VehiclePassportOwnerName | ПТС: Наименование (ф. и. о.) собственника | 400 |
| issuer_address | VehiclePassportIssuerAddress | ПТС: Адрес организации, выдавшей паспорт | 393 |
| type_approval_date | VehiclePassportTypeApprovalDate | ПТС: Дата одобрения типа ТС | 391 |
| owner_address | VehiclePassportOwnerAddress | ПТС: Адрес собственника ТС | 395 |
| registration_date | VehiclePassportRegistrationDate | ПТС: Дата регистрации | 396 |
| certificate_series | VehiclePassportCertificateSeries | ПТС: Серия свидетельства о регистрации ТС | 397 |
| certificate_number | VehiclePassportCertificateNumber | ПТС: Номер свидетельства о регистрации ТС | 398 |
| registration_number | VehiclePassportRegistrationPlate | ПТС: Регистрационный знак | 399 |
| sale_date | VehiclePassportDateOfSale | ПТС: Дата продажи (передачи) | 401 |
| ownership_document | VehiclePassportOwnershipDocument | ПТС: Документ на право собственности | 402 |
| type_approval_number | VehiclePassportTypeApprovalNumber | ПТС: Одобрение типа ТС № | 403 |
| engine_type | VehiclePassportEngineType | ПТС: Тип двигателя | 404 |

Without a confirmed destination: `engine_number`, `engine_power_hp`, `engine_power_kw`, `export_country`, `issue_date`, `issued_by`, `make_model`, `type_approval_issuer`.

## epts

| OCR field | Pyrus code | Pyrus label | Example ID |
|---|---|---|---|
| passport_number |  | Номер ПТС/ЭПТС | 321 |
| vin_pin | VehiclePassportVIN | ИДЕНТИФИКАЦИОННЫЙ НОМЕР (VIN) / ЗАВОДСКОЙ НОМЕР МАШИНЫ (РАМЫ) | 314 |
| chassis_number | VehiclePassportChassisNumber | ШАССИ (РАМА) № | 315 |
| make | VehiclePassportMark | МАРКА | 316 |
| model |  | МОДЕЛЬ ТС | 388 |
| body_number | VehiclePassportBodyworkNumber | КУЗОВ (КАБИНА, ПРИЦЕП) №: | 318 |
| manufacture_year | VehiclePassportManufactureYear | ГОД ИЗГОТОВЛЕНИЯ ТС | 319 |
| category_convention | VehiclePassportCategory | Категория ТС(Док.) | 292 |
| max_permissible_mass_kg | VehiclePassportMaximumWeight | Максимальная масса | 320 |
| environmental_class | VehiclePassportEnvironmentalClass | ПТС: Экологический класс | 322 |
| customs_declaration | VehiclePassportDeclarationNumber | ПТС: Номер таможенной декларации | 323 |
| extract_date | VehiclePassportFormationDate | ПТС: Дата формирования выписки | 324 |
| purpose_name | VehiclePassportName | ПТС: Наименование транспортного средства | 325 |
| body_color | VehiclePassportColor | ПТС: Цвет кузова | 326 |
| engine_make_type | VehiclePassportEngine | ПТС: Двигатель | 327 |
| engine_displacement_cm3 | VehiclePassportCylindersVolume | ПТС: Рабочий объем двигателя | 328 |
| curb_mass_kg | VehiclePassportWeight | ПТС: Масса транспортного средства | 331 |
| manufacturer | VehiclePassportManufacturer | ПТС: Изготовитель | 332 |
| modification | VehiclePassportModification | ПТС: Модификация | 333 |
| category_tr_ts | VehiclePassportCategoryTRTS | ПТС: Категория в соответствии с ТР ТС 018/2011 | 334 |
| issued_by | VehiclePassportOrganizationName | ПТС: Наименование организации (органа), оформившей электронный паспорт транспортного средства | 335 |
| color_shade | VehiclePassportColorBySpecification | ПТС: Оттенок цвета в соответствии со спецификацией организации-изготовителя ТС (шасси) | 336 |
| wheel_formula | VehiclePassportChassisConfiguration | ПТС: Колесная формула/ведущие колеса | 337 |
| fuel_type | VehiclePassportFuelType | ПТС: Вид топлива | 338 |
| transmission_type | VehiclePassportTransmission | ПТС: Трансмиссия (тип) | 339 |
| safety_document | VehiclePassportConfrimingDocument | ПТС: Документ, подтверждающий соответствие обязательным требованиям безопасности | 340 |
| emergency_device_number | VehiclePassportEmergencyCallDevice | ПТС: Сведения об идентификационном номере устройства вызова экстренных оперативных служб | 341 |
| manufacturer_address | VehiclePassportManufacturerAddress | ПТС: Адрес изготовителя | 342 |
| issuer_information | VehiclePassportOrganizationInfo | ПТС: Иная информация организации, оформившей электронный паспорт | 343 |
| base_passport_number | VehiclePassportChassisPassportNumber | ПТС: Номер паспорта базового ТС (шасси) | 344 |
| valid_territory | VehiclePassportTerritory | ПТС: Территория, где применяется статус «Действующий» | 345 |
| other_restrictions | VehiclePassportOtherRestrictions | ПТС: Ограничения (обременения) за исключением таможенных ограничений | 346 |
| seats | VehiclePassportSeatsQty | ПТС: Количество мест для сидения | 347 |
| passenger_capacity | VehiclePassportPassengerCapacity | ПТС: Пассажировместимость | 348 |
| customs_restrictions | VehiclePassportCustomsRestrictions | ПТС: Таможенные ограничения | 349 |
| subtype | VehiclePassportSubType | ПТС: Подтип (ЭПТС или ЭПСМ) | 350 |
| owner_name | VehiclePassportOwner | ПТС: Собственник | 352 |
| issuer_address | VehiclePassportIssuerAddress | ПТС: Адрес организации, выдавшей паспорт | 393 |
| type_approval_date | VehiclePassportTypeApprovalDate | ПТС: Дата одобрения типа ТС | 391 |
| owner_address | VehiclePassportOwnerAddress | ПТС: Адрес собственника ТС | 395 |
| registration_date | VehiclePassportRegistrationDate | ПТС: Дата регистрации | 396 |
| certificate_series | VehiclePassportCertificateSeries | ПТС: Серия свидетельства о регистрации ТС | 397 |
| certificate_number | VehiclePassportCertificateNumber | ПТС: Номер свидетельства о регистрации ТС | 398 |
| sale_date | VehiclePassportDateOfSale | ПТС: Дата продажи (передачи) | 401 |
| ownership_document | VehiclePassportOwnershipDocument | ПТС: Документ на право собственности | 402 |
| engine_type | VehiclePassportEngineType | ПТС: Тип двигателя | 404 |

Without a confirmed destination: `commercial_name`, `engine_number`, `engine_power_kw`, `export_country`, `issue_date`, `passport_issue_date`, `passport_status`, `type_approval_issuer`.

## sts

| OCR field | Pyrus code | Pyrus label | Example ID |
|---|---|---|---|
| vin_pin | VehiclePassportVIN | ИДЕНТИФИКАЦИОННЫЙ НОМЕР (VIN) / ЗАВОДСКОЙ НОМЕР МАШИНЫ (РАМЫ) | 314 |
| chassis_number | VehiclePassportChassisNumber | ШАССИ (РАМА) № | 315 |
| body_number | VehiclePassportBodyworkNumber | КУЗОВ (КАБИНА, ПРИЦЕП) №: | 318 |
| manufacture_year | VehiclePassportManufactureYear | ГОД ИЗГОТОВЛЕНИЯ ТС | 319 |
| category | VehiclePassportCategory | Категория ТС(Док.) | 292 |
| max_permissible_mass_kg | VehiclePassportMaximumWeight | Максимальная масса | 320 |
| body_color | VehiclePassportColor | ПТС: Цвет кузова | 326 |
| environmental_class | VehiclePassportEnvironmentalClass | ПТС: Экологический класс | 322 |
| type_approval_number | VehiclePassportTypeApprovalNumber | ПТС: Одобрение типа ТС № | 403 |
| curb_mass_kg | VehiclePassportWeight | ПТС: Масса транспортного средства | 331 |
| registration_number | VehiclePassportRegistrationPlate | ПТС: Регистрационный знак | 399 |
| certificate_series | VehiclePassportCertificateSeries | ПТС: Серия свидетельства о регистрации ТС | 397 |
| certificate_number | VehiclePassportCertificateNumber | ПТС: Номер свидетельства о регистрации ТС | 398 |
| vehicle_passport_number |  | Номер ПТС/ЭПТС | 321 |

Without a confirmed destination: `issue_date`, `issued_by`, `make_model`, `owner_address`, `owner_name`, `vehicle_type`.

## psm

| OCR field | Pyrus code | Pyrus label | Example ID |
|---|---|---|---|
| passport_number | PsmDocNum | ПСМ: Номер документа | 353 |
| issue_date | PsmDocDate | ПСМ: Дата выдачи | 354 |
| make_model | PsmVehicleName | ПСМ: Наименование и марка машины | 355 |
| manufacturer | PsmManufacturerName | ПСМ: Предприятие-изготовитель | 356 |
| manufacturer_address | PsmManufacturerAddress | ПСМ: Адрес предприятия-изготовителя | 357 |
| conformity_number | PsmCertificateOfConformityNumber | ПСМ: Номер сертификата соответствия | 358 |
| conformity_date | PsmCertificateOfConformityDate | ПСМ: Дата сертификата соответствия | 359 |
| conformity_issuer | PsmCertificateOfConformityIssuer | ПСМ: Кем выдан | 360 |
| inspection_number | PsmActNum | ПСМ: Номер акта гостехосмотра | 361 |
| inspection_date | PsmActDate | ПСМ: Дата акта гостехосмотра | 362 |
| manufacture_year | PsmManufactureYear | ПСМ: Год выпуска | 363 |
| machine_number | PsmChassisNumber | ПСМ: Заводской № машины (рамы) | 364 |
| engine_number | PsmEngineNumber | ПСМ: Двигатель № | 365 |
| gearbox_number | PsmGearboxNumber | ПСМ: Коробка передач № | 366 |
| driving_axles_number | PsmMainDrivingAxles | ПСМ: Основной ведущий мост (мосты) № | 367 |
| body_color | PsmColor | ПСМ: Цвет машины | 368 |
| propulsion_type | PsmPropulsionType | ПСМ: Вид движителя | 369 |
| power_full | PsmMaximalPower | ПСМ: Мощность двигателя, кВт (л. с.) | 370 |
| curb_mass_kg | PsmCurbWeight | ПСМ: Конструкционная масса | 371 |
| maximum_speed | PsmMaximalSpeed | ПСМ: Максимальная конструктивная скорость, км/ч | 372 |
| dimensions | PsmSize | ПСМ: Габаритные размеры, мм | 373 |
| owner_name | PsmOwnerName | ПСМ: Наименование собственника | 374 |
| owner_address | PsmOwnerAddress | ПСМ: Адрес собственника | 375 |
| certificate_series | PsmCertificateSeries | ПСМ: Серия свидетельства о регистрации | 376 |
| certificate_number | PsmCertificateNumber | ПСМ: Номер свидетельства о регистрации | 377 |
| registration_number | PsmRegistrationPlate | ПСМ: Регистрационный знак | 378 |
| registration_date | PsmRegistrationDate | ПСМ: Дата регистрации | 379 |
| registration_issuer | PsmIssuer | ПСМ: Выдано государственной инспекцией гостехнадзора | 380 |
| deregistration_date | PsmDeRegistrationDate | ПСМ: Дата снятия с учета | 381 |
| new_owner_name | PsmNewOwnerName | ПСМ: Наименование (фио) нового владельца | 382 |
| new_owner_address | PsmNewOwnerAddress | ПСМ: Адрес нового владельца | 383 |
| sale_date | PsmDateOfSale | ПСМ: Дата продажи (передачи) | 384 |
| old_owner_name | PsmOldOwnerName | ПСМ: Наименование (фио) владельца | 385 |
| old_owner_address | PsmOldOwnerAddress | ПСМ: Адрес владельца | 386 |

Without a confirmed destination: none.

## passport

| OCR field | Pyrus code | Pyrus label | Example ID |
|---|---|---|---|
| last_name | LastName | Фамилия | 284 |
| first_name | FirstName | Имя | 307 |
| middle_name | MiddleName | Отчество | 308 |
| sex | Sex | Пол | 309 |
| birth_date | BirthDate | Дата рождения | 310 |
| birth_place | BirthPlace | Место рождения | 311 |
| series | Series | Серия | 285 |
| number | DocumentNumber | Номер | 286 |
| issued_by | GivenBy | Кем выдан | 287 |
| issue_date | GivenDate | Дата выдачи | 312 |
| subdivision_code | SubdivisionCode | Код подразделения | 313 |
| registration_address |  | Адрес регистрации | 288 |

Without a confirmed destination: none.
