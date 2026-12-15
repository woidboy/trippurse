# SPDX-License-Identifier: GPL-3.0-or-later

"""Active ISO 4217 currencies: code, number of decimals, name."""

_TABLE = """
AED 2 UAE Dirham|AFN 2 Afghani|ALL 2 Albanian Lek|AMD 2 Armenian Dram|AOA 2 Angolan Kwanza
ARS 2 Argentine Peso|AUD 2 Australian Dollar|AWG 2 Aruban Florin|AZN 2 Azerbaijani Manat
BAM 2 Convertible Mark|BBD 2 Barbados Dollar|BDT 2 Bangladeshi Taka|BHD 3 Bahraini Dinar
BIF 0 Burundi Franc|BMD 2 Bermudian Dollar|BND 2 Brunei Dollar|BOB 2 Boliviano|BRL 2 Brazilian Real
BSD 2 Bahamian Dollar|BTN 2 Bhutanese Ngultrum|BWP 2 Botswana Pula|BYN 2 Belarusian Ruble
BZD 2 Belize Dollar|CAD 2 Canadian Dollar|CDF 2 Congolese Franc|CHF 2 Swiss Franc|CLP 0 Chilean Peso
CNY 2 Chinese Yuan|COP 2 Colombian Peso|CRC 2 Costa Rican Colón|CUP 2 Cuban Peso|CVE 2 Cape Verde Escudo
CZK 2 Czech Koruna|DJF 0 Djibouti Franc|DKK 2 Danish Krone|DOP 2 Dominican Peso|DZD 2 Algerian Dinar
EGP 2 Egyptian Pound|ERN 2 Eritrean Nakfa|ETB 2 Ethiopian Birr|EUR 2 Euro|FJD 2 Fiji Dollar
FKP 2 Falkland Islands Pound|GBP 2 Pound Sterling|GEL 2 Georgian Lari|GHS 2 Ghana Cedi|GIP 2 Gibraltar Pound
GMD 2 Gambian Dalasi|GNF 0 Guinean Franc|GTQ 2 Guatemalan Quetzal|GYD 2 Guyana Dollar|HKD 2 Hong Kong Dollar
HNL 2 Honduran Lempira|HTG 2 Haitian Gourde|HUF 2 Hungarian Forint|IDR 2 Indonesian Rupiah
ILS 2 Israeli New Shekel|INR 2 Indian Rupee|IQD 3 Iraqi Dinar|IRR 2 Iranian Rial|ISK 0 Icelandic Króna
JMD 2 Jamaican Dollar|JOD 3 Jordanian Dinar|JPY 0 Japanese Yen|KES 2 Kenyan Shilling|KGS 2 Kyrgyzstani Som
KHR 2 Cambodian Riel|KMF 0 Comorian Franc|KRW 0 South Korean Won|KWD 3 Kuwaiti Dinar|KYD 2 Cayman Islands Dollar
KZT 2 Kazakhstani Tenge|LAK 2 Lao Kip|LBP 2 Lebanese Pound|LKR 2 Sri Lanka Rupee|LRD 2 Liberian Dollar
LSL 2 Lesotho Loti|LYD 3 Libyan Dinar|MAD 2 Moroccan Dirham|MDL 2 Moldovan Leu|MGA 2 Malagasy Ariary
MKD 2 Macedonian Denar|MMK 2 Myanmar Kyat|MNT 2 Mongolian Tögrög|MOP 2 Macanese Pataca|MRU 2 Mauritanian Ouguiya
MUR 2 Mauritius Rupee|MVR 2 Maldivian Rufiyaa|MWK 2 Malawi Kwacha|MXN 2 Mexican Peso|MYR 2 Malaysian Ringgit
MZN 2 Mozambique Metical|NAD 2 Namibia Dollar|NGN 2 Nigerian Naira|NIO 2 Nicaraguan Córdoba|NOK 2 Norwegian Krone
NPR 2 Nepalese Rupee|NZD 2 New Zealand Dollar|OMR 3 Omani Rial|PAB 2 Panamanian Balboa|PEN 2 Peruvian Sol
PGK 2 Papua New Guinean Kina|PHP 2 Philippine Peso|PKR 2 Pakistani Rupee|PLN 2 Polish Złoty|PYG 0 Paraguayan Guaraní
QAR 2 Qatari Riyal|RON 2 Romanian Leu|RSD 2 Serbian Dinar|RUB 2 Russian Ruble|RWF 0 Rwanda Franc|SAR 2 Saudi Riyal
SBD 2 Solomon Islands Dollar|SCR 2 Seychelles Rupee|SDG 2 Sudanese Pound|SEK 2 Swedish Krona|SGD 2 Singapore Dollar
SHP 2 Saint Helena Pound|SLE 2 Sierra Leonean Leone|SOS 2 Somali Shilling|SRD 2 Surinam Dollar
SSP 2 South Sudanese Pound|STN 2 São Tomé Dobra|SYP 2 Syrian Pound|SZL 2 Swazi Lilangeni|THB 2 Thai Baht
TJS 2 Tajikistani Somoni|TMT 2 Turkmenistan Manat|TND 3 Tunisian Dinar|TOP 2 Tongan Paʻanga|TRY 2 Turkish Lira
TTD 2 Trinidad and Tobago Dollar|TWD 2 New Taiwan Dollar|TZS 2 Tanzanian Shilling|UAH 2 Ukrainian Hryvnia
UGX 0 Uganda Shilling|USD 2 US Dollar|UYU 2 Uruguayan Peso|UZS 2 Uzbekistan Sum|VES 2 Venezuelan Bolívar
VND 0 Vietnamese Đồng|VUV 0 Vanuatu Vatu|WST 2 Samoan Tālā|XAF 0 Central African CFA Franc
XCD 2 East Caribbean Dollar|XCG 2 Caribbean Guilder|XOF 0 West African CFA Franc|XPF 0 CFP Franc|YER 2 Yemeni Rial
ZAR 2 South African Rand|ZMW 2 Zambian Kwacha|ZWG 2 Zimbabwe Gold
"""

CURRENCIES = {}
for _item in _TABLE.strip().replace("\n", "|").split("|"):
    _code, _digits, _name = _item.split(" ", 2)
    CURRENCIES[_code] = (int(_digits), _name)

SYMBOLS = {"EUR": "€", "GBP": "£", "USD": "$", "JPY": "¥"}


def decimals(code):
    return CURRENCIES[code][0]


def name(code):
    return CURRENCIES[code][1]
