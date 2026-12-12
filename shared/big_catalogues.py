"""Eight long catalogues, one for each supplier from Chapter 7."""
import random
from supplier_sheets import SUPPLIERS, PRICES

PRODUCTS = ["Black pepper", "Turmeric powder", "Cumin seeds", "Coriander seeds",
            "Fennel seeds", "Cloves", "Nutmeg", "Star anise", "Mustard seeds",
            "Fenugreek", "Paprika", "Chilli flakes", "Bay leaves", "Saffron",
            "Vanilla pods", "Sesame seeds", "Poppy seeds", "Dried mint",
            "Oregano", "Thyme", "Sea salt", "Brown sugar", "Honey", "Green tea",
            "Black tea", "White tea", "Rooibos", "Hibiscus", "Chamomile",
            "Lemongrass", "Rice flour", "Oat flour", "Cocoa powder",
            "Coconut flakes", "Almond meal", "Cashew pieces", "Dried dates",
            "Raisins", "Dried apricots", "Tamarind paste"]
SIZES = ["100 g tin", "250 g bag", "500 g bag", "1 kg bag", "5 kg sack",
         "25 kg sack", "box of 20", "jar of 200 g"]

def build_catalogue(i, lines=720):
    rnd = random.Random(1000 + i)        # the same catalogue every time
    name, town = SUPPLIERS[i][0], SUPPLIERS[i][1]
    cardamom, ginger, card_ok, ginger_ok = PRICES[i]
    stock = lambda ok: "in stock" if ok else "OUT OF STOCK"
    rows = []
    for _ in range(lines):               # ordinary products fill the list
        code = 10000 + rnd.randrange(90000)
        item = f"{rnd.choice(PRODUCTS)}, {rnd.choice(SIZES)}"
        status = "OUT OF STOCK" if rnd.random() < 0.08 else "in stock"
        rows.append(f"{code} | {item} | {rnd.randint(2, 400)} coins | {status}")
    # three lookalikes for each item we care about, and the real line
    for word, real, ok in [("Cardamom", cardamom, card_ok),
                           ("Ginger", ginger, ginger_ok)]:
        extras = {"Cardamom": ["Cardamom tea bags, box of 20",
                               "Ground cardamom, jar of 100 g",
                               "Cardamom husk, 5 kg sack"],
                  "Ginger": ["Ginger biscuits, box of 20",
                             "Ginger candy, jar of 200 g",
                             "Ground ginger, jar of 100 g"]}[word]
        for text in extras:
            rows[rnd.randrange(len(rows))] = (
                f"{10000 + rnd.randrange(90000)} | {text} | "
                f"{rnd.randint(2, 40)} coins | in stock")
        kind = ("whole green pods" if word == "Cardamom" else "dried root")
        rows[rnd.randrange(150, 420)] = (
            f"{10000 + rnd.randrange(90000)} | {word}, {kind}, per kilogram | "
            f"{real} coins | {stock(ok)}")
    head = f"CATALOGUE of {name}, {town}. Prices are in coins.\n"
    return head + "\n".join(rows)

CATALOGUES = [build_catalogue(i) for i in range(len(SUPPLIERS))]
