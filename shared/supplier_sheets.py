"""The eight supplier sheets from Chapter 7."""
# the eight suppliers: name, town, year founded, minimum order, delivery days
SUPPLIERS = [
    ("Green Valley Spice Co", "Munnar", 1987, 20, 3),
    ("Harbour Tea Traders", "Mombasa", 1994, 50, 5),
    ("Sunrise Agro", "Kandy", 2003, 25, 4),
    ("Blue Hill Growers", "Darjeeling", 1979, 30, 2),
    ("Maple Lane Supply", "Vancouver", 2011, 40, 6),
    ("Golden Leaf Merchants", "Guwahati", 1991, 15, 3),
    ("Riverbend Farms", "Chiang Mai", 2006, 35, 4),
    ("Coastal Spice House", "Zanzibar", 1998, 10, 7),
]
# price per kilogram in coins, then whether it is in stock (cardamom, ginger)
PRICES = [(58, 9.0, True, True), (61, 8.5, True, True), (49, 9.5, False, True),
          (55, 7.8, True, True), (57, 8.2, True, True), (53, 8.9, True, True),
          (60, 7.1, True, False), (54, 8.0, True, True)]

def build_sheet(i):
    name, town, year, minimum, days = SUPPLIERS[i]
    card, ginger, card_ok, ginger_ok = PRICES[i]
    stock = lambda ok: "in stock" if ok else "OUT OF STOCK"   # table wording
    return f"""SUPPLIER SHEET: {name}
Based in {town} and trading since {year}. We are a family run business and we
pack every order by hand. Please read the whole sheet before you order, because
our terms change from season to season and we cannot honour old quotes.

PRICES PER KILOGRAM (coins)
  cardamom      {card:>5}   {stock(card_ok)}
  ginger        {ginger:>5}   {stock(ginger_ok)}
  tea leaves    {12 + i:>5}   in stock
  cinnamon      {20 + i:>5}   in stock
  milk powder   {7 + i * 0.5:>5}   in stock

DELIVERY
The minimum order is {minimum} kilograms. Orders placed before noon leave the
same day and arrive in about {days} days. Orders over 200 coins ship free, and
smaller orders pay a flat 6 coin handling fee. We cannot deliver on public
holidays, and during the harvest weeks the delivery time may grow by two days.

PAYMENT AND RETURNS
Payment is due within 14 days of delivery. Any bag that arrives damaged will be
replaced at no charge if you send us a photo within 48 hours. Spices that were
opened cannot be returned. Large buyers who order every month can ask our
office for a standing price, which is reviewed every quarter.

PACKING AND CERTIFICATES
Spices are packed in sealed bags of 1, 5 or 25 kilograms, and every bag carries
a batch number so that we can trace it back to the field it grew in. Our
{town} warehouse is inspected twice a year, and our organic certificate is
renewed each spring. Tea leaves are packed in foil lined sacks to keep them dry.

SEASON CALENDAR
Cardamom is harvested from October to January, ginger from December to March,
and tea leaves are picked all year with two busy flushes in spring and autumn.
Prices on this sheet are fixed until the end of the month. After that they may
move by a few coins, up or down, depending on the harvest and on the weather.

A NOTE FROM THE OFFICE
This season our {town} warehouse was repainted and our packing line was moved
closer to the loading door, so orders now leave about an hour earlier than
last year. Our founder still signs the first order of every new customer, and
we are always glad to hear which blends you make with our spices."""

SHEETS = [build_sheet(i) for i in range(len(SUPPLIERS))]   # all eight
