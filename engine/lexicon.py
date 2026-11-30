"""Surface forms -> catalogue values.

Canonical values (categories, colours, brands, sizes) are read from the catalogue at start-up;
this file only adds the ways shoppers actually say them: synonyms, spoken sizes, number words,
and Hindi–English (Hinglish) forms. Multi-word phrases are matched longest-first.
"""

# --- categories -------------------------------------------------------------------------------
# A phrase may map to one category or to a *set* (an ambiguous word such as "shoes").
CATEGORY_PHRASES = {
    "running shoes": ["running shoes", "running shoe", "runners", "runner", "jogging shoes",
                      "jogging shoe", "sports shoes", "sport shoes", "trainers", "running sneakers",
                      "joggers shoes", "marathon shoes", "daud ke joote", "running ke joote",
                      "running joote"],
    "sneakers": ["sneakers", "sneaker", "casual shoes", "casual shoe", "casual sneakers",
                 "canvas shoes", "kicks", "lifestyle shoes", "casual joote"],
    "sandals": ["sandals", "sandal", "slides", "slide", "floaters", "floater", "flip flops",
                "flip-flops", "flipflops", "slippers", "chappals", "chappal", "slipper", "sliders"],
    "t-shirts": ["t-shirts", "t-shirt", "t shirts", "t shirt", "tshirts", "tshirt", "tee",
                 "tees", "tee shirt", "tee-shirt", "round neck", "crew neck"],
    "shirts": ["shirts", "shirt", "formal shirt", "casual shirt", "button down", "button-down"],
    "jeans": ["jeans", "jean", "denims", "denim", "denim jeans", "denim pants"],
    "dresses": ["dresses", "dress", "frock", "gown", "maxi", "midi"],
    "kurtas": ["kurtas", "kurta", "kurti", "kurtis", "ethnic top"],
    "hoodies": ["hoodies", "hoodie", "hooded sweatshirt", "hooded sweatshirts", "hoody",
                "sweatshirt", "sweatshirts", "pullover"],
    "jackets": ["jackets", "jacket", "bomber", "windcheater", "wind cheater", "puffer", "blazer",
                "coat"],
    "track pants": ["track pants", "trackpants", "track pant", "trackpant", "joggers", "jogger",
                    "sweatpants", "sweat pants", "tracks", "lowers", "lower", "trackies",
                    "jogger pants"],
    "backpacks": ["backpacks", "backpack", "rucksack", "rucksacks", "bag pack", "bagpack",
                  "school bag", "college bag", "laptop bag", "bag", "bags", "daypack"],
    "caps": ["caps", "cap", "baseball cap", "hat", "topi"],
    "headphones": ["headphones", "headphone", "headset", "headsets", "earphones", "earphone",
                   "earbuds", "earbud", "buds", "cans", "over-ear", "over ear"],
    "watches": ["watches", "watch", "wristwatch", "wrist watch", "wrist-watch", "ghadi", "ghari"],
    "wallets": ["wallets", "wallet", "purse", "billfold", "card holder", "cardholder", "batua"],
}
# Words that narrow the category to a set but not to one value.
CATEGORY_SETS = {
    "shoes": {"running shoes", "sneakers"},
    "shoe": {"running shoes", "sneakers"},
    "joote": {"running shoes", "sneakers"},
    "jute": {"running shoes", "sneakers"},
    "footwear": {"running shoes", "sneakers", "sandals"},
}
# A word that, on its own, is only the *start* of a category phrase: wait before deciding.
CATEGORY_PREFIXES = {"running", "jogging", "casual", "sports", "sport", "t", "tee", "track",
                     "hooded", "flip", "bag", "wrist", "baseball", "denim", "formal", "school",
                     "college", "laptop", "card", "button", "round", "crew", "wind", "sweat",
                     "over", "canvas", "lifestyle", "maxi", "daud"}

# --- colours ----------------------------------------------------------------------------------
COLOUR_PHRASES = {
    "black": ["black", "jet black", "kaala", "kala", "kaali", "kali", "kaale", "kale"],
    "white": ["white", "off white", "off-white", "safed", "safaid", "safeid", "ivory", "cream white"],
    "navy": ["navy", "navy blue", "dark blue", "midnight blue", "neevi"],
    "blue": ["blue", "light blue", "sky blue", "royal blue", "neela", "nila", "neeli", "nili",
             "neele", "aasmani", "asmani", "cobalt"],
    "red": ["red", "laal", "lal", "crimson", "scarlet"],
    "green": ["green", "hara", "hari", "hare", "dark green", "bottle green", "forest green"],
    "olive": ["olive", "olive green", "army green", "military green", "jaitooni", "olive-green"],
    "grey": ["grey", "gray", "charcoal", "ash", "slate", "saleti", "sleti", "dark grey",
             "light grey", "dark gray", "light gray"],
    "beige": ["beige", "cream", "khaki", "sand", "off white beige", "biscuit"],
    "brown": ["brown", "bhura", "bhuri", "bhure", "chocolate", "coffee", "chocolate brown"],
    "maroon": ["maroon", "burgundy", "wine", "mehroon", "maroon red", "oxblood"],
    "yellow": ["yellow", "peela", "peeli", "peele", "mustard", "lemon yellow"],
    "pink": ["pink", "gulabi", "rose", "baby pink", "blush", "peach pink"],
    "gold": ["gold", "golden", "sunehra", "sunehri", "rose gold"],
    "silver": ["silver", "chandi", "chaandi", "chrome", "silver tone"],
    "tan": ["tan", "camel", "tan brown", "cognac"],
}
# "olive" or "navy" may still grow into "olive green" / "navy blue": same value, no wait needed.

# --- sizes ------------------------------------------------------------------------------------
SIZE_WORDS = {
    "xs": "XS", "x-small": "XS", "extra small": "XS", "xsmall": "XS",
    "s": "S", "small": "S", "sm": "S",
    "m": "M", "medium": "M", "med": "M", "mid": "M",
    "l": "L", "large": "L", "lg": "L",
    "xl": "XL", "extra large": "XL", "x-large": "XL", "xlarge": "XL", "x large": "XL",
    "xxl": "XXL", "2xl": "XXL", "double xl": "XXL", "double extra large": "XXL",
    "xx-large": "XXL", "xx large": "XXL", "double x l": "XXL", "extra extra large": "XXL",
}
# Words that, alone, are only the start of a size phrase.
SIZE_PREFIXES = {"extra", "double", "x", "xx", "triple"}
# Letter sizes that are also common English/Hindi words: only a size when a cue is nearby.
WEAK_SIZE_TOKENS = {"s", "m", "l", "small", "large", "medium", "mid", "med", "sm", "lg"}

# --- numbers ----------------------------------------------------------------------------------
UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
    # Hindi
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6,
    "chhah": 6, "che": 6, "saat": 7, "aath": 8, "aat": 8, "nau": 9, "das": 10, "gyarah": 11,
    "barah": 12, "baarah": 12, "terah": 13, "chaudah": 14, "pandrah": 15, "pandra": 15,
    "solah": 16, "satrah": 17, "atharah": 18, "unnis": 19, "bees": 20, "pachchees": 25,
    "pachees": 25, "tees": 30, "chalees": 40, "chalis": 40, "pachaas": 50, "pachas": 50,
}
SCALES = {"hundred": 100, "thousand": 1000, "k": 1000, "grand": 1000, "lakh": 100000,
          "sau": 100, "hazaar": 1000, "hazar": 1000, "hajaar": 1000, "hajar": 1000}
# Hindi fractional prefixes: saadhe teen hazaar = 3500, dedh hazaar = 1500, dhai = 2500.
FRACTIONS = {"saadhe": 0.5, "sadhe": 0.5, "saade": 0.5, "dedh": 1.5, "dhai": 2.5, "dhaai": 2.5,
             "paune": -0.25, "sawa": 0.25}
# Ambiguous number words that are also ordinary words: only numbers next to another number cue.
WEAK_NUMBER_WORDS = {"do", "ek", "teen", "char", "che", "aat", "bees", "tees", "das", "one", "sau"}

# --- cues -------------------------------------------------------------------------------------
PRICE_BEFORE = ["under", "below", "less than", "within", "max", "maximum", "up to", "upto",
                "budget", "budget of", "not more than", "no more than", "at most", "not above",
                "not over", "cheaper than", "lower than", "rs", "rs.", "inr", "price",
                "around", "about", "approx", "range", "budget is", "max budget", "under rs",
                "below rs", "under ₹", "₹", "less then", "below ₹", "upper limit"]
PRICE_AFTER = ["rupees", "rupee", "rs", "bucks", "tak", "se kam", "ke andar", "ke neeche",
               "ke under", "only", "max", "or less", "and below", "ya kam", "ke aas paas"]
SIZE_BEFORE = ["size", "sized", "uk", "waist", "us", "eu", "number", "no", "no."]
SIZE_AFTER = ["size", "uk", "number", "waist", "sized", "wala", "waala"]

# Self-repair markers (English + Hindi). After one, the next value for a slot replaces the old.
REPAIR_MARKERS = ["no wait", "wait", "sorry", "oops", "i mean", "i meant", "make that",
                  "make it", "change that to", "change it to", "change that", "actually",
                  "rather", "scratch that", "not that", "correction", "nahi", "nahin",
                  "matlab", "mera matlab", "i mean to say", "or rather", "no no", "hmm no",
                  "on second thought", "instead"]
# Phrases that announce an additional constraint after the request sounded finished.
LATE_MARKERS = ["also", "oh and", "and make sure", "one more thing", "make sure", "and in",
                "aur", "aur haan", "plus", "oh, and", "it has to be", "it should be", "must be",
                "preferably", "ideally"]
NEGATORS = {"not", "no", "except", "without", "avoid", "but"}

# --- Devanagari (hi-IN speech-to-text output) -> Roman Hinglish --------------------------------
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
DEVANAGARI_WORDS = {
    "काला": "kaala", "काली": "kaali", "काले": "kaale", "सफ़ेद": "safed", "सफेद": "safed",
    "लाल": "laal", "नीला": "neela", "नीली": "neeli", "नीले": "neele", "हरा": "hara", "हरी": "hari",
    "पीला": "peela", "पीली": "peeli", "गुलाबी": "gulabi", "भूरा": "bhura", "भूरी": "bhuri",
    "सुनहरा": "sunehra", "सुनहरी": "sunehri", "चांदी": "chandi", "ग्रे": "grey", "नेवी": "navy",
    "मरून": "maroon", "बेज": "beige", "ऑलिव": "olive", "ब्लैक": "black", "व्हाइट": "white", "ब्लू": "blue",
    "रेड": "red", "ग्रीन": "green", "पिंक": "pink", "येलो": "yellow", "ब्राउन": "brown",
    "एक": "ek", "दो": "do", "तीन": "teen", "चार": "chaar", "पांच": "paanch", "पाँच": "paanch",
    "छह": "chhe", "छः": "chhe", "सात": "saat", "आठ": "aath", "नौ": "nau", "दस": "das",
    "ग्यारह": "gyarah", "बारह": "barah", "पंद्रह": "pandrah", "सत्रह": "satrah", "बीस": "bees",
    "सौ": "sau", "हज़ार": "hazaar", "हजार": "hazaar", "साढ़े": "saadhe", "साढे": "saadhe",
    "डेढ़": "dedh", "डेढ": "dedh", "ढाई": "dhai", "पौने": "paune", "सवा": "sawa",
    "तक": "tak", "से": "se", "कम": "kam", "के": "ke", "अंदर": "andar", "नीचे": "neeche",
    "रुपये": "rupees", "रुपए": "rupees", "रुपया": "rupees", "बजट": "budget",
    "नहीं": "nahi", "नही": "nahi", "मतलब": "matlab", "सॉरी": "sorry", "रुको": "wait",
    "साइज": "size", "साइज़": "size", "नंबर": "number", "यूके": "uk",
    "जूते": "joote", "जूता": "joote", "चप्पल": "chappal", "कुर्ता": "kurta", "कुर्ती": "kurti",
    "जैकेट": "jacket", "शर्ट": "shirt", "टीशर्ट": "tshirt", "टी-शर्ट": "t-shirt", "जींस": "jeans",
    "ड्रेस": "dress", "हुडी": "hoodie", "टोपी": "topi", "कैप": "cap", "घड़ी": "ghadi", "बटुआ": "batua",
    "बैग": "bag", "बैकपैक": "backpack", "हेडफोन": "headphones", "वॉलेट": "wallet",
    "स्मॉल": "small", "मीडियम": "medium", "लार्ज": "large", "एक्स्ट्रा": "extra", "डबल": "double",
    "चाहिए": "chahiye", "मुझे": "mujhe", "दिखाओ": "dikhao", "और": "aur", "का": "ka", "की": "ki",
    "वाला": "wala", "वाली": "wali", "भैया": "bhaiya", "हाँ": "haan", "हां": "haan", "ले": "le", "लो": "lo",
}
