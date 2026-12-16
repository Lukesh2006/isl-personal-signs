"""The sign vocabulary in five languages, with word types for the grammar layer.

This file is the source of truth. After editing it, run:

    python cloud/lexicon/build.py

which writes cloud/public/lexicon.json (for the page) and cloud/api/_lexicon.py (for the server).

Each entry: label -> (type, English, Tamil, Hindi, Telugu, Malayalam, extra spellings).
Types: greeting, pronoun, noun, adjective, verb, place, time, colour, question.
Extra spellings are matched on letters only and may be in any script (romanised forms help
people who type "vanakkam" or "nandri" in Latin letters).

Tamil and Hindi were written with care; Telugu and Malayalam need a native speaker's review.
Correct any word here and rebuild.
"""

LANGUAGES = {
    "en": {"name": "English", "speech": "en-IN"},
    "ta": {"name": "தமிழ்", "speech": "ta-IN"},
    "hi": {"name": "हिन्दी", "speech": "hi-IN"},
    "te": {"name": "తెలుగు", "speech": "te-IN"},
    "ml": {"name": "മലയാളം", "speech": "ml-IN"},
}

# label: (type, en, ta, hi, te, ml, extra spellings)
WORDS = {
    # greetings
    "hello": ("greeting", "hello", "வணக்கம்", "नमस्ते", "నమస్కారం", "നമസ്കാരം", ["hi", "hey", "vanakkam", "namaste", "namaskaram", "namaskar", "హలో", "ഹലോ", "ஹலோ", "हैलो"]),
    "how_are_you": ("greeting", "how are you", "எப்படி இருக்கிறீர்கள்", "आप कैसे हैं", "మీరు ఎలా ఉన్నారు", "സുഖമാണോ", ["how r u", "eppadi irukkinga", "eppadi irukeenga", "kaise ho", "kaise hain", "ela unnaru", "sukhamano", "எப்படி இருக்கீங்க", "कैसे हो"]),
    "alright": ("greeting", "alright", "சரி", "ठीक है", "సరే", "ശരി", ["ok", "okay", "all right", "fine", "sari", "theek hai", "theek", "sare", "shari", "சரிதான்"]),
    "good_morning": ("greeting", "good morning", "காலை வணக்கம்", "सुप्रभात", "శుభోదయం", "സുപ്രഭാതം", ["morning", "gm", "kaalai vanakkam", "suprabhat", "subhodayam", "suprabhatham", "गुड मॉर्निंग"]),
    "good_afternoon": ("greeting", "good afternoon", "மதிய வணக்கம்", "शुभ दोपहर", "శుభ మధ్యాహ్నం", "ശുഭ ഉച്ച", ["afternoon", "madhiya vanakkam", "shubh dopahar"]),
    "good_evening": ("greeting", "good evening", "மாலை வணக்கம்", "शुभ संध्या", "శుభ సాయంత్రం", "ശുഭ സായാഹ്നം", ["evening", "maalai vanakkam", "shubh sandhya", "subha sayantram"]),
    "good_night": ("greeting", "good night", "இனிய இரவு", "शुभ रात्रि", "శుభ రాత్రి", "ശുഭ രാത്രി", ["night", "gn", "iniya iravu", "shubh ratri", "subha ratri"]),
    "thank_you": ("greeting", "thank you", "நன்றி", "धन्यवाद", "ధన్యవాదాలు", "നന്ദി", ["thanks", "thx", "nandri", "dhanyavad", "dhanyavaad", "dhanyavadalu", "nanni", "shukriya", "शुक्रिया"]),
    "pleased": ("adjective", "pleased", "மகிழ்ச்சி", "प्रसन्न", "సంతోషం", "സന്തോഷം", ["glad", "magizhchi", "prasann", "santosham", "santhosham"]),
    # pronouns
    "i": ("pronoun", "I", "நான்", "मैं", "నేను", "ഞാൻ", ["me", "im", "i'm", "myself", "naan", "nan", "main", "mai", "nenu", "njan", "jaan", "enakku", "naaku", "mujhe", "enikku", "எனக்கு", "मुझे", "నాకు", "എനിക്ക്"]),
    "you": ("pronoun", "you", "நீ", "तुम", "నువ్వు", "നീ", ["u", "nee", "tum", "tu", "nuvvu", "आप", "aap", "unakku", "tumhe", "neeku", "ninakku", "உனக்கு", "तुम्हें", "నీకు", "നിനക്ക്"]),
    "he": ("pronoun", "he", "அவன்", "वह", "అతను", "അവൻ", ["him", "avan", "woh", "vah", "atanu", "avanu"]),
    "she": ("pronoun", "she", "அவள்", "वह", "ఆమె", "അവൾ", ["her", "aval", "ame", "aval"]),
    "it": ("pronoun", "it", "அது", "यह", "అది", "അത്", ["adhu", "athu", "yeh", "yah", "adi"]),
    "you_plural": ("pronoun", "you all", "நீங்கள்", "आप सब", "మీరు", "നിങ്ങൾ", ["yall", "you all", "everyone", "neenga", "neengal", "aap sab", "meeru", "ningal"]),
    # people
    "son": ("noun", "son", "மகன்", "बेटा", "కొడుకు", "മകൻ", ["magan", "beta", "koduku", "makan"]),
    "daughter": ("noun", "daughter", "மகள்", "बेटी", "కూతురు", "മകൾ", ["magal", "beti", "kuthuru", "makal"]),
    "mother": ("noun", "mother", "அம்மா", "माँ", "అమ్మ", "അമ്മ", ["mom", "mum", "amma", "maa", "mata", "माता", "mummy"]),
    "father": ("noun", "father", "அப்பா", "पिता", "నాన్న", "അച്ഛൻ", ["dad", "papa", "appa", "pita", "nanna", "achan", "पापा", "daddy"]),
    "man": ("noun", "man", "ஆண்", "आदमी", "మనిషి", "പുരുഷൻ", ["guy", "aan", "aadmi", "manishi", "purushan", "मनुष्य"]),
    "sister": ("noun", "sister", "சகோதரி", "बहन", "సోదరి", "സഹോദരി", ["sis", "akka", "thangai", "sagothari", "behen", "bahan", "sodari", "sahodari", "அக்கா", "தங்கை"]),
    "wife": ("noun", "wife", "மனைவி", "पत्नी", "భార్య", "ഭാര്യ", ["manaivi", "patni", "bharya", "biwi", "बीवी"]),
    "queen": ("noun", "queen", "ராணி", "रानी", "రాణి", "രാജ്ഞി", ["rani", "raani", "rajni"]),
    "president": ("noun", "president", "ஜனாதிபதி", "राष्ट्रपति", "అధ్యక్షుడు", "പ്രസിഡന്റ്", ["janathipathi", "rashtrapati", "adhyakshudu"]),
    "neighbour": ("noun", "neighbour", "அண்டை வீட்டார்", "पड़ोसी", "పొరుగువారు", "അയൽക്കാരൻ", ["neighbor", "padosi", "poruguvaru", "ayalkaran", "பக்கத்து வீட்டுக்காரர்"]),
    "boy": ("noun", "boy", "பையன்", "लड़का", "అబ్బాయి", "ആൺകുട്ടി", ["paiyan", "ladka", "abbayi", "aankutti"]),
    "girl": ("noun", "girl", "பெண்", "लड़की", "అమ్మాయి", "പെൺകുട്ടി", ["pen", "ponnu", "ladki", "ammayi", "penkutti", "பொண்ணு"]),
    "child": ("noun", "child", "குழந்தை", "बच्चा", "పిల్లవాడు", "കുട്ടി", ["kid", "kids", "children", "kuzhandhai", "bachcha", "baccha", "pillavadu", "kutti"]),
    "adult": ("noun", "adult", "பெரியவர்", "वयस्क", "పెద్దవారు", "മുതിർന്നയാൾ", ["periyavar", "vayask", "peddavaru"]),
    "friend": ("noun", "friend", "நண்பன்", "दोस्त", "స్నేహితుడు", "സുഹൃത്ത്", ["nanban", "nanbar", "dost", "mitra", "snehitudu", "suhruth", "நண்பர்", "मित्र"]),
    "crowd": ("noun", "crowd", "கூட்டம்", "भीड़", "గుంపు", "ആൾക്കൂട്ടം", ["kootam", "bheed", "gumpu"]),
    # adjectives
    "poor": ("adjective", "poor", "ஏழை", "गरीब", "పేద", "ദരിദ്രൻ", ["ezhai", "gareeb", "garib", "peda", "pavam", "പാവം"]),
    "tight": ("adjective", "tight", "இறுக்கமான", "तंग", "బిగుతుగా", "ഇറുകിയ", ["irukkamana", "tang", "bigutu"]),
    "low": ("adjective", "low", "தாழ்வான", "नीचा", "తక్కువ", "താഴ്ന്ന", ["thaazhvana", "neecha", "takkuva"]),
    "shallow": ("adjective", "shallow", "ஆழமற்ற", "उथला", "లోతు లేని", "ആഴം കുറഞ്ഞ", ["aazhamatra", "uthla"]),
    "happy": ("adjective", "happy", "மகிழ்ச்சியான", "खुश", "సంతోషంగా", "സന്തോഷം", ["glad", "magizhchi", "khush", "santosham", "santhosham", "சந்தோஷம்"]),
    "alive": ("adjective", "alive", "உயிருடன்", "जीवित", "బ్రతికి", "ജീവനോടെ", ["uyirudan", "jeevit", "zinda", "ज़िंदा"]),
    "famous": ("adjective", "famous", "பிரபலமான", "प्रसिद्ध", "ప్రసిద్ధ", "പ്രശസ്തൻ", ["pirabalamana", "prasiddh", "mashhoor", "मशहूर"]),
    "beautiful": ("adjective", "beautiful", "அழகான", "सुंदर", "అందమైన", "സുന്ദരം", ["pretty", "azhagana", "azhagu", "sundar", "andamaina", "sundaram", "அழகு"]),
    "long": ("adjective", "long", "நீளமான", "लंबा", "పొడవైన", "നീളമുള്ള", ["neelamana", "lamba", "podavaina"]),
    "wide": ("adjective", "wide", "அகலமான", "चौड़ा", "వెడల్పైన", "വീതിയുള്ള", ["agalamana", "chauda", "vedalpaina"]),
    "narrow": ("adjective", "narrow", "குறுகலான", "संकरा", "ఇరుకైన", "ഇടുങ്ങിയ", ["kurugalana", "sankara", "irukaina"]),
    "slow": ("adjective", "slow", "மெதுவான", "धीमा", "నెమ్మదిగా", "പതുക്കെ", ["medhuvana", "dheema", "nemmadiga", "pathukke"]),
    "cold": ("adjective", "cold", "குளிர்", "ठंडा", "చల్లగా", "തണുപ്പ്", ["kulir", "thanda", "challaga", "thanuppu"]),
    "warm": ("adjective", "warm", "வெதுவெதுப்பான", "गर्म", "వెచ్చగా", "ചൂട്", ["hot", "veduvedupana", "garam", "vechaga", "choodu", "சூடு"]),
    "new": ("adjective", "new", "புதிய", "नया", "కొత్త", "പുതിയ", ["pudhiya", "puthiya", "naya", "kotha", "kottha", "puthiya"]),
    "old": ("adjective", "old", "பழைய", "पुराना", "పాత", "പഴയ", ["pazhaiya", "purana", "paata", "pazhaya"]),
    "young": ("adjective", "young", "இளம்", "जवान", "యువ", "ചെറുപ്പം", ["ilam", "jawan", "yuva", "cheruppam"]),
    "good": ("adjective", "good", "நல்ல", "अच्छा", "మంచి", "നല്ല", ["nalla", "nalladhu", "accha", "achha", "manchi", "nallathu", "நல்லது", "நல்லா", "நன்றாக", "நல்லபடி", "ठीक", "बढ़िया", "బాగా", "బాగుంది", "നന്നായി"]),
    "bad": ("adjective", "bad", "கெட்ட", "बुरा", "చెడ్డ", "മോശം", ["ketta", "kettadhu", "bura", "kharab", "chedda", "mosham", "ख़राब"]),
    "dry": ("adjective", "dry", "உலர்ந்த", "सूखा", "ఎండిన", "ഉണങ്ങിയ", ["ularndha", "sukha", "endina"]),
    "sick": ("adjective", "sick", "உடம்பு சரியில்லை", "बीमार", "అనారోగ్యం", "അസുഖം", ["ill", "unwell", "udambu sariyillai", "beemar", "bimar", "anarogyam", "asukham", "நோய்"]),
    "healthy": ("adjective", "healthy", "ஆரோக்கியமான", "स्वस्थ", "ఆరోగ్యంగా", "ആരോഗ്യം", ["aarokkiyamana", "swasth", "arogyam", "arogyanga"]),
    # colours
    "blue": ("colour", "blue", "நீலம்", "नीला", "నీలం", "നീല", ["neelam", "neela", "nila"]),
    "yellow": ("colour", "yellow", "மஞ்சள்", "पीला", "పసుపు", "മഞ്ഞ", ["manjal", "peela", "pasupu", "manja"]),
    "brown": ("colour", "brown", "பழுப்பு", "भूरा", "గోధుమ రంగు", "തവിട്ട്", ["pazhuppu", "bhura", "godhuma", "thavittu"]),
    "orange": ("colour", "orange", "ஆரஞ்சு", "नारंगी", "నారింజ", "ഓറഞ്ച്", ["aaranju", "narangi", "narinja"]),
    "grey": ("colour", "grey", "சாம்பல்", "धूसर", "బూడిద", "ചാരനിറം", ["gray", "saambal", "dhoosar", "sleti", "स्लेटी", "boodida"]),
    "colour": ("noun", "colour", "நிறம்", "रंग", "రంగు", "നിറം", ["color", "niram", "rang", "rangu"]),
    # time
    "thursday": ("time", "Thursday", "வியாழன்", "गुरुवार", "గురువారం", "വ്യാഴാഴ്ച", ["viyazhan", "viyazhakizhamai", "guruvar", "guruvaram", "vyazhazhcha", "வியாழக்கிழமை"]),
    "month": ("time", "month", "மாதம்", "महीना", "నెల", "മാസം", ["maadham", "matham", "mahina", "nela", "masam"]),
    "hour": ("time", "hour", "மணி நேரம்", "घंटा", "గంట", "മണിക്കൂർ", ["mani neram", "ghanta", "ganta", "manikkoor"]),
    "minute": ("time", "minute", "நிமிடம்", "मिनट", "నిమిషం", "മിനിറ്റ്", ["nimidam", "minat", "nimisham"]),
    # home
    "bedroom": ("place", "bedroom", "படுக்கையறை", "शयनकक्ष", "పడకగది", "കിടപ്പുമുറി", ["padukkai arai", "bedroom", "shayan kaksh", "padakagadi", "kidappumuri", "बेडरूम"]),
    "pencil": ("noun", "pencil", "பென்சில்", "पेंसिल", "పెన్సిల్", "പെൻസിൽ", ["pensil"]),
    "soap": ("noun", "soap", "சோப்பு", "साबुन", "సబ్బు", "സോപ്പ്", ["soppu", "sabun", "sabbu"]),
    "key": ("noun", "key", "சாவி", "चाबी", "తాళం చెవి", "താക്കോൽ", ["saavi", "chabi", "chaabi", "talam chevi", "thakkol"]),
    "telephone": ("noun", "telephone", "தொலைபேசி", "टेलीफोन", "టెలిఫోన్", "ടെലിഫോൺ", ["phone", "mobile", "cell", "tholaipesi", "fon", "फ़ोन", "ఫోన్", "ഫോൺ", "போன்"]),
    "box": ("noun", "box", "பெட்டி", "डिब्बा", "పెట్టె", "പെട്ടി", ["petti", "dibba", "pette"]),
    "ring": ("noun", "ring", "மோதிரம்", "अंगूठी", "ఉంగరం", "മോതിരം", ["modhiram", "mothiram", "angoothi", "ungaram"]),
    "tool": ("noun", "tool", "கருவி", "औज़ार", "పనిముట్టు", "ഉപകരണം", ["karuvi", "auzar", "panimuttu", "upakaranam"]),
    # places
    "city": ("place", "city", "நகரம்", "शहर", "నగరం", "നഗരം", ["town", "nagaram", "shahar", "sheher", "nagaram"]),
    "house": ("place", "house", "வீடு", "घर", "ఇల్లు", "വീട്", ["home", "veedu", "ghar", "illu", "veedu"]),
    "train_station": ("place", "train station", "ரயில் நிலையம்", "रेलवे स्टेशन", "రైల్వే స్టేషన్", "റെയിൽവേ സ്റ്റേഷൻ", ["station", "railway station", "rayil nilayam", "railway", "रेलवे"]),
    "restaurant": ("place", "restaurant", "உணவகம்", "रेस्तरां", "రెస్టారెంట్", "റെസ്റ്റോറന്റ്", ["hotel", "unavagam", "restaurant", "होटल", "ஹோட்டல்"]),
    "school": ("place", "school", "பள்ளி", "स्कूल", "పాఠశాల", "സ്കൂൾ", ["palli", "pallikoodam", "skool", "vidyalay", "patashala", "பள்ளிக்கூடம்", "विद्यालय", "പള്ളിക്കൂടം"]),
    "office": ("place", "office", "அலுவலகம்", "दफ़्तर", "కార్యాలయం", "ഓഫീസ്", ["aluvalagam", "daftar", "karyalayam", "ऑफिस", "ஆபீஸ்"]),
    "university": ("place", "university", "பல்கலைக்கழகம்", "विश्वविद्यालय", "విశ్వవిద్యాలయం", "സർവകലാശാല", ["college", "palkalaikazhagam", "vishwavidyalay", "university", "कॉलेज", "காலேஜ்"]),
    "park": ("place", "park", "பூங்கா", "पार्क", "పార్క్", "പാർക്ക്", ["poonga", "garden", "बाग़", "udyan"]),
    "hospital": ("place", "hospital", "மருத்துவமனை", "अस्पताल", "ఆసుపత్రి", "ആശുപത്രി", ["maruthuvamanai", "aspatal", "asupatri", "ashupathri", "ஆஸ்பத்திரி"]),
    "temple": ("place", "temple", "கோவில்", "मंदिर", "గుడి", "ക്ഷേത്രം", ["kovil", "koil", "mandir", "gudi", "kshethram", "ambalam", "അമ്പലം"]),
    "india": ("place", "India", "இந்தியா", "भारत", "భారతదేశం", "ഇന്ത്യ", ["bharat", "bharath", "indhiya", "இந்தியா"]),
    "ground": ("place", "ground", "மைதானம்", "मैदान", "మైదానం", "മൈതാനം", ["field", "playground", "maidhanam", "maidan", "maidanam"]),
    "bank": ("place", "bank", "வங்கி", "बैंक", "బ్యాంకు", "ബാങ്ക്", ["vangi", "baink"]),
    "location": ("place", "location", "இடம்", "जगह", "స్థలం", "സ്ഥലം", ["place", "idam", "jagah", "sthalam", "sthan", "स्थान"]),
    # transport
    "plane": ("noun", "plane", "விமானம்", "हवाई जहाज़", "విమానం", "വിമാനം", ["aeroplane", "airplane", "flight", "vimanam", "hawai jahaz", "jahaz"]),
    "car": ("noun", "car", "கார்", "कार", "కారు", "കാർ", ["kaar", "gaadi", "गाड़ी", "auto"]),
    "bicycle": ("noun", "bicycle", "சைக்கிள்", "साइकिल", "సైకిల్", "സൈക്കിൾ", ["cycle", "bike", "saikil", "saikal"]),
    "bus": ("noun", "bus", "பஸ்", "बस", "బస్సు", "ബസ്", ["bas", "basu", "பேருந்து", "perundhu"]),
    "boat": ("noun", "boat", "படகு", "नाव", "పడవ", "വള്ളം", ["ship", "padagu", "naav", "nav", "padava", "vallam", "boat"]),
    "train_ticket": ("noun", "train ticket", "ரயில் டிக்கெட்", "ट्रेन टिकट", "రైలు టికెట్", "ട്രെയിൻ ടിക്കറ്റ്", ["ticket", "rayil ticket", "train tikat"]),
    "transportation": ("noun", "transport", "போக்குவரத்து", "परिवहन", "రవాణా", "ഗതാഗതം", ["transportation", "pokkuvarathu", "parivahan", "ravana", "gathagatham", "vehicle", "vahan", "वाहन"]),
    # animals
    "fish": ("noun", "fish", "மீன்", "मछली", "చేప", "മീൻ", ["meen", "machhli", "machli", "chepa"]),
    "bird": ("noun", "bird", "பறவை", "चिड़िया", "పక్షి", "പക്ഷി", ["paravai", "chidiya", "pakshi"]),
    "cow": ("noun", "cow", "பசு", "गाय", "ఆవు", "പശു", ["pasu", "maadu", "gaay", "gai", "aavu", "pashu", "மாடு"]),
    "animal": ("noun", "animal", "விலங்கு", "जानवर", "జంతువు", "മൃഗം", ["vilangu", "janwar", "janvar", "janthuvu", "mrugam", "pashu", "पशु"]),
    # clothes
    "dress": ("noun", "dress", "உடை", "पोशाक", "దుస్తులు", "വസ്ത്രം", ["udai", "poshak", "dustulu", "vasthram", "ड्रेस", "ட்ரெஸ்"]),
    "suit": ("noun", "suit", "சூட்", "सूट", "సూట్", "സ്യൂട്ട്", ["soot", "coat", "कोट"]),
    "t-shirt": ("noun", "t-shirt", "டி-ஷர்ட்", "टी-शर्ट", "టీ-షర్ట్", "ടി-ഷർട്ട്", ["tshirt", "tee", "t shirt", "shirt", "सर्ट", "ஷர்ட்"]),
    "pant": ("noun", "pant", "பேண்ட்", "पैंट", "ప్యాంటు", "പാന്റ്", ["pants", "trousers", "paint", "pent"]),
    "shoes": ("noun", "shoes", "ஷூ", "जूते", "బూట్లు", "ഷൂ", ["shoe", "shoo", "joote", "jute", "bootlu", "cheruppu", "செருப்பு", "ചെരുപ്പ്"]),
    "pocket": ("noun", "pocket", "பாக்கெட்", "जेब", "జేబు", "പോക്കറ്റ്", ["paakket", "jeb", "jebu"]),
    "clothing": ("noun", "clothing", "ஆடை", "कपड़े", "బట్టలు", "വസ്ത്രങ്ങൾ", ["clothes", "aadai", "thuni", "kapde", "kapda", "battalu", "vasthrangal", "துணி", "कपड़ा"]),
    # electronics, jobs, society
    "fan": ("noun", "fan", "மின்விசிறி", "पंखा", "ఫ్యాన్", "ഫാൻ", ["minvisiri", "pankha", "fyan", "ஃபேன்"]),
    "camera": ("noun", "camera", "கேமரா", "कैमरा", "కెమెరా", "ക്യാമറ", ["kemara", "kaimra"]),
    "reporter": ("noun", "reporter", "நிருபர்", "रिपोर्टर", "రిపోర్టర్", "റിപ്പോർട്ടർ", ["journalist", "nirubar", "patrakar", "पत्रकार"]),
    "war": ("noun", "war", "போர்", "युद्ध", "యుద్ధం", "യുദ്ധം", ["por", "yudh", "yuddh", "yuddham", "jang", "जंग"]),
    "death": ("noun", "death", "மரணம்", "मृत्यु", "మరణం", "മരണം", ["maranam", "mrityu", "maut", "मौत", "சாவு"]),
    "sign": ("noun", "sign", "சைகை", "संकेत", "సంకేతం", "ആംഗ്യം", ["saigai", "sanket", "sanketam", "angyam", "ishara", "इशारा"]),
    "medicine": ("noun", "medicine", "மருந்து", "दवा", "మందు", "മരുന്ന്", ["marundhu", "marunthu", "dawa", "dava", "mandu", "marunnu", "doctor", "डॉक्टर", "டாக்டர்"]),
}

# Pronoun forms the grammar needs: subject, object, possessive, dative ("to me"), and the
# person key used to pick verb endings and the copula.
PRONOUNS = {
    "i":          {"person": "1s", "en": ("I", "me", "my"), "ta": ("நான்", "என்னை", "என்", "எனக்கு"), "hi": ("मैं", "मुझे", "मेरा", "मुझे"), "te": ("నేను", "నన్ను", "నా", "నాకు"), "ml": ("ഞാൻ", "എന്നെ", "എന്റെ", "എനിക്ക്")},
    "you":        {"person": "2s", "en": ("you", "you", "your"), "ta": ("நீ", "உன்னை", "உன்", "உனக்கு"), "hi": ("तुम", "तुम्हें", "तुम्हारा", "तुम्हें"), "te": ("నువ్వు", "నిన్ను", "నీ", "నీకు"), "ml": ("നീ", "നിന്നെ", "നിന്റെ", "നിനക്ക്")},
    "he":         {"person": "3m", "en": ("he", "him", "his"), "ta": ("அவன்", "அவனை", "அவன்", "அவனுக்கு"), "hi": ("वह", "उसे", "उसका", "उसे"), "te": ("అతను", "అతన్ని", "అతని", "అతనికి"), "ml": ("അവൻ", "അവനെ", "അവന്റെ", "അവന്")},
    "she":        {"person": "3f", "en": ("she", "her", "her"), "ta": ("அவள்", "அவளை", "அவள்", "அவளுக்கு"), "hi": ("वह", "उसे", "उसकी", "उसे"), "te": ("ఆమె", "ఆమెను", "ఆమె", "ఆమెకు"), "ml": ("അവൾ", "അവളെ", "അവളുടെ", "അവൾക്ക്")},
    "it":         {"person": "3n", "en": ("it", "it", "its"), "ta": ("அது", "அதை", "அதன்", "அதற்கு"), "hi": ("यह", "इसे", "इसका", "इसे"), "te": ("అది", "దాన్ని", "దాని", "దానికి"), "ml": ("അത്", "അതിനെ", "അതിന്റെ", "അതിന്")},
    "you_plural": {"person": "2p", "en": ("you all", "you all", "your"), "ta": ("நீங்கள்", "உங்களை", "உங்கள்", "உங்களுக்கு"), "hi": ("आप सब", "आप सबको", "आपका", "आप सबको"), "te": ("మీరు", "మిమ్మల్ని", "మీ", "మీకు"), "ml": ("നിങ്ങൾ", "നിങ്ങളെ", "നിങ്ങളുടെ", "നിങ്ങൾക്ക്")},
}

# Common verbs the team is likely to teach, with the present-tense forms the grammar needs.
# Tamil: stem that takes the person ending (ேன் ாய் ான் ாள் து ீர்கள்). Hindi: stem + ता/ती/ते.
# Telugu: the "I" form; other persons replace the ending. Malayalam: one form for everyone.
# "dative" verbs (want, like, need) take the subject in the dative case: "எனக்கு ... வேண்டும்".
VERBS = {
    "go":    {"en": "go",    "ta": "போகிற",        "hi": "जा",       "te": "వెళ్తున్నాను",      "ml": "പോകുന്നു",        "extra": ["going", "went", "poo", "po", "jao", "vellu", "pokunnu", "போ", "जाना", "goes", "pogiren", "poren", "pogum", "ja", "jaa", "jata", "jaata", "jati", "veltunnanu", "velthunnanu", "pokuvaan"]},
    "come":  {"en": "come",  "ta": "வருகிற",       "hi": "आ",        "te": "వస్తున్నాను",       "ml": "വരുന്നു",          "extra": ["coming", "vaa", "va", "aao", "raa", "varunnu", "வா", "आना", "comes", "varen", "varugiren", "varuven", "aa", "aata", "aati", "ra", "vastunnanu", "vasthunnanu"]},
    "eat":   {"en": "eat",   "ta": "சாப்பிடுகிற",  "hi": "खा",       "te": "తింటున్నాను",       "ml": "കഴിക്കുന്നു",     "extra": ["eating", "saapidu", "sapidu", "khao", "khana", "tinu", "kazhikkunnu", "சாப்பிடு", "खाना", "eats", "sapdren", "sapidugiren", "kha", "khata", "khaata", "khati", "tintunnanu", "thintunnanu", "kazhikkuka"]},
    "drink": {"en": "drink", "ta": "குடிக்கிற",     "hi": "पी",       "te": "తాగుతున్నాను",      "ml": "കുടിക്കുന്നു",     "extra": ["drinking", "kudi", "piyo", "peena", "thagu", "kudikkunnu", "குடி", "पीना", "drinks", "kudikiren", "pi", "pita", "peeta", "tagu", "tagutunnanu", "thagutunnanu"]},
    "see":   {"en": "see",   "ta": "பார்க்கிற",     "hi": "देख",      "te": "చూస్తున్నాను",      "ml": "കാണുന്നു",         "extra": ["look", "watch", "paar", "paaru", "dekho", "dekhna", "choodu", "kaanunnu", "பார்", "देखना", "sees", "paakiren", "parkiren", "dekh", "dekhta", "dekhti", "chustunnanu", "choostunnanu", "kanunnu"]},
    "give":  {"en": "give",  "ta": "கொடுக்கிற",    "hi": "दे",       "te": "ఇస్తున్నాను",       "ml": "കൊടുക്കുന്നു",     "extra": ["giving", "kodu", "do", "dena", "ivvu", "kodukkunnu", "கொடு", "देना", "gives", "kodukiren", "de", "deta", "deti", "istunnanu", "isthunnanu"]},
    "help":  {"en": "help",  "ta": "உதவுகிற",      "hi": "मदद कर",   "te": "సహాయం చేస్తున్నాను", "ml": "സഹായിക്കുന്നു",   "extra": ["helping", "udhavu", "uthavi", "madad", "sahayam", "sahayikkunnu", "உதவி", "मदद", "helps", "udhavuren", "madad karo", "madad karta", "sahayam chestunnanu"]},
    "sleep": {"en": "sleep", "ta": "தூங்குகிற",    "hi": "सो",       "te": "నిద్రపోతున్నాను",   "ml": "ഉറങ്ങുന്നു",      "extra": ["sleeping", "thoongu", "sona", "nidra", "urangunnu", "தூங்கு", "सोना", "sleeps", "thoonguren", "so", "sota", "soti", "nidrapotunnanu"]},
    "work":  {"en": "work",  "ta": "வேலை செய்கிற", "hi": "काम कर",   "te": "పని చేస్తున్నాను",  "ml": "ജോലി ചെയ്യുന്നു", "extra": ["working", "velai", "kaam", "pani", "joli", "வேலை", "काम", "works", "velai seiren", "kaam karo", "kaam karta", "pani chestunnanu", "joli cheyyunnu"]},
    "study": {"en": "study", "ta": "படிக்கிற",      "hi": "पढ़",      "te": "చదువుతున్నాను",     "ml": "പഠിക്കുന്നു",     "extra": ["learn", "read", "padi", "padho", "padhna", "chaduvu", "padikkunnu", "படி", "पढ़ना", "studies", "padikiren", "padh", "padhta", "padhti", "chaduvutunnanu"]},
    "play":  {"en": "play",  "ta": "விளையாடுகிற",  "hi": "खेल",      "te": "ఆడుతున్నాను",       "ml": "കളിക്കുന്നു",     "extra": ["playing", "vilaiyaadu", "khelo", "khelna", "aadu", "kalikkunnu", "விளையாடு", "खेलना", "plays", "vilayaduren", "khel", "khelta", "khelti", "adutunnanu"]},
    "buy":   {"en": "buy",   "ta": "வாங்குகிற",    "hi": "खरीद",     "te": "కొంటున్నాను",       "ml": "വാങ്ങുന്നു",      "extra": ["buying", "vaangu", "kharido", "kharidna", "konu", "vangunnu", "வாங்கு", "खरीदना", "buys", "vanguren", "kharid", "kharidta", "kontunnanu"]},
    "want":  {"en": "want",  "ta": "வேண்டும்",     "hi": "चाहिए",    "te": "కావాలి",           "ml": "വേണം",            "dative": True, "extra": ["need", "wants", "venum", "vendum", "chahiye", "kavali", "venam", "வேணும்", "chahie", "kaavali"]},
    "like":  {"en": "like",  "ta": "பிடிக்கும்",    "hi": "पसंद है",  "te": "ఇష్టం",            "ml": "ഇഷ്ടമാണ്",         "dative": True, "extra": ["likes", "love", "pidikkum", "pasand", "ishtam", "ishtamanu", "பிடிக்கும்", "pidikum", "istam"]},
}

# Words ISL leaves out when a sentence is typed (articles, "is", most prepositions), in any script.
FILLERS = ["a", "an", "the", "is", "am", "are", "was", "were", "be", "to", "of", "for", "and", "please", "do", "does", "did",
           "will", "very", "so", "at", "in", "on", "with", "this", "that", "there", "here", "it's", "its",
           # Tamil / Hindi / Telugu / Malayalam copulas and particles
           "இது", "அது", "உள்ளது", "இருக்கிறது", "ஆகும்", "है", "हैं", "हूँ", "हो", "यह", "वह", "को", "का", "की", "के", "में", "पर",
           "रहा", "रही", "रहे", "ఇది", "అది", "ఉంది", "ఉన్నాను", "ఉన్నావు", "ఉన్నారు", "కి", "లో", "ഇത്", "അത്", "ആണ്", "ഉണ്ട്", "ആകുന്നു",
           # the same, typed in Latin letters
           "hai", "hain", "hoon", "hu", "ho", "raha", "rahi", "rahe", "yeh", "yah", "ye", "woh", "wo", "ka", "ki", "ke", "ko", "mein", "me", "par",
           "idhu", "ithu", "idu", "adhu", "athu", "irukku", "iruku", "irukkiren", "irukken", "irukkirathu", "irukkiradhu",
           "idi", "adi", "undi", "unnanu", "unnaru", "unnavu", "aanu", "anu", "aan", "undu",
           # "I am / you are / he is ..." forms of the Indian copulas, spoken and colloquial
           "இருக்கிறேன்", "இருக்கிறாய்", "இருக்கிறான்", "இருக்கிறாள்", "இருக்கிறார்", "இருக்கிறார்கள்", "இருக்கிறீர்கள்", "இருக்கிறோம்",
           "இருக்கேன்", "இருக்கே", "இருக்கான்", "இருக்காள்", "இருக்காங்க", "இருக்கீங்க", "இருக்கோம்", "இருக்கு", "இருக்கும்", "தான்", "ஆ",
           "ఉన్నాడు", "ఉన్నాం", "ఉన్నాయి", "ఉంటుంది", "అవును", "ഉണ്ടോ", "ആണോ", "ഉണ്ടായിരുന്നു", "ആയിരുന്നു", "ഇതാ",
           "irukken", "irukkiraai", "irukkaan", "irukkaal", "irukkaar", "irukkaanga", "irukkeenga", "irukkom", "thaan", "unnadu", "unnam", "ano", "undo"]
