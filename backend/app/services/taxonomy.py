"""Skills, degrees, industries and places the matcher recognises.

Skill line format:  Name | alias, alias | implies, implies
"implies" means someone with this skill also has the implied one (PostgreSQL implies SQL).
Case-sensitive aliases are written with a leading "=" (=Go, =R) because they are ordinary words.
Anything not listed still works: a person's own skills are searched for word by word in each job.
"""
import re
import unicodedata
from dataclasses import dataclass, field

TECHNICAL = """
Python||
Java|core java|
JavaScript|java script, ecmascript, es6|
TypeScript||JavaScript
C|=C|
C++|cpp|
C#|c sharp, csharp|
Go|golang, =Go|
Rust|=Rust|
Ruby||
PHP||
Swift|=Swift|
Kotlin||
Scala||
R|=R|
MATLAB||
Perl||
Bash|shell scripting, shell script, unix shell|
PowerShell||
SQL||
PL/SQL|plsql, pl sql|SQL
T-SQL|tsql, transact-sql|SQL
VBA|visual basic|
COBOL||
ABAP|sap abap|
Apex|salesforce apex|
HTML|html5|
CSS|css3|
Sass|scss|CSS
React|react.js, reactjs|JavaScript
React Native||React, JavaScript
Next.js|nextjs|React, JavaScript
Angular|angularjs, angular.js|JavaScript
Vue|vue.js, vuejs|JavaScript
Svelte||JavaScript
Redux||React
jQuery||JavaScript
Tailwind CSS|tailwind|CSS
Bootstrap||CSS
Webpack||
Node.js|nodejs, node js|JavaScript
Express|express.js, expressjs|Node.js, JavaScript
NestJS|nest.js|Node.js, TypeScript
Django||Python
Flask||Python
FastAPI||Python
Spring|spring framework|Java
Spring Boot|springboot|Spring, Java
Hibernate|jpa|Java
.NET|dotnet, .net core, asp.net|
Laravel||PHP
Ruby on Rails|rails|Ruby
GraphQL||
REST APIs|rest api, restful, restful api, restful apis, rest services, restful services|
SOAP|soap api, soap web services|
gRPC||
Microservices|microservice, micro services|
Android|android sdk, android development|
iOS|ios development|
Flutter||
SwiftUI||Swift
PostgreSQL|postgres|SQL
MySQL||SQL
SQL Server|mssql, ms sql, microsoft sql server|SQL
Oracle Database|oracle db, oracle sql|SQL
MongoDB|mongo|NoSQL
NoSQL|no-sql|
Redis||
Cassandra||NoSQL
DynamoDB||NoSQL, AWS
Elasticsearch|elastic search, opensearch|
Neo4j||
Snowflake||SQL
BigQuery|big query|SQL, Google Cloud
Redshift|amazon redshift|SQL, AWS
Databricks||
AWS|amazon web services|
Azure|microsoft azure|
Google Cloud|gcp, google cloud platform|
AWS Lambda|lambda functions|AWS
EC2|amazon ec2|AWS
S3|amazon s3|AWS
Docker|containerization, containerisation|
Kubernetes|k8s, eks, aks, gke|Docker
Helm|helm charts|Kubernetes
Terraform||Infrastructure as Code
Infrastructure as Code|iac|
Ansible||
Jenkins||CI/CD
GitHub Actions||CI/CD, Git
GitLab CI|gitlab ci/cd|CI/CD, Git
CI/CD|ci cd, continuous integration, continuous delivery, continuous deployment|
Git|github, gitlab, bitbucket, version control|
Linux|unix, ubuntu, red hat, rhel|
Nginx||
Networking|tcp/ip, computer networks, lan/wan|
Cisco|ccna, ccnp|Networking
Active Directory||
VMware|vsphere|
Prometheus||
Grafana||
Splunk||
Datadog||
Kafka|apache kafka|
RabbitMQ||
Celery||Python
Airflow|apache airflow|
Spark|apache spark, pyspark|
Hadoop|hdfs|
Hive|apache hive|SQL
dbt|=dbt|SQL
ETL|elt, etl pipelines, data pipelines, data pipeline|
Informatica||ETL
Talend||ETL
SSIS|sql server integration services|ETL, SQL
Data Warehousing|data warehouse, data warehouses|
Data Modeling|data modelling|
Data Engineering||
Data Analysis|data analytics, data analyst|
Pandas||Python
NumPy||Python
SciPy||Python
scikit-learn|sklearn, scikit learn|Machine Learning, Python
TensorFlow||Deep Learning, Machine Learning
PyTorch||Deep Learning, Machine Learning
Keras||Deep Learning, Machine Learning
Machine Learning|ml models, ml algorithms|
Deep Learning|neural networks|Machine Learning
Natural Language Processing|nlp|Machine Learning
Computer Vision|opencv, image processing|Machine Learning
Generative AI|genai, gen ai, gen-ai|
Large Language Models|llm, llms|Generative AI
LangChain||Large Language Models
RAG|retrieval augmented generation, retrieval-augmented generation|Large Language Models
Prompt Engineering||Generative AI
MLOps|ml ops|Machine Learning
Statistics|statistical analysis, statistical modeling, statistical modelling|
A/B Testing|ab testing, split testing|
Power BI|powerbi|Data Visualization
Tableau||Data Visualization
Looker|looker studio|Data Visualization
Qlik|qlikview, qlik sense|Data Visualization
Data Visualization|data visualisation, dashboards|
DAX||Power BI
Excel|ms excel, microsoft excel, advanced excel|
Microsoft Office|ms office, ms-office|
SAS||
SPSS||
Alteryx||ETL
SAP|sap erp|
SAP FICO|sap fi, sap fi/co|SAP
SAP MM||SAP
SAP SD||SAP
SAP HANA|s/4hana, s4hana|SAP
SAP SuccessFactors|successfactors|SAP
Oracle ERP|oracle fusion, oracle ebs, oracle e-business suite|
Salesforce|sfdc, salesforce crm|CRM
Salesforce Lightning|lwc, lightning web components|Salesforce
HubSpot||CRM
Zoho|zoho crm|CRM
CRM|crm software, crm tools|
ServiceNow|service now|
Workday|workday hcm|
Tally|tally erp, tally prime|
QuickBooks||
Selenium||Test Automation
Cypress||Test Automation
Playwright||Test Automation
Appium||Test Automation
Test Automation|automation testing, automated testing, qa automation|Software Testing
Manual Testing||Software Testing
Software Testing|quality assurance, qa testing, functional testing, regression testing|
API Testing||Software Testing
Postman||API Testing
JMeter|performance testing, load testing|Software Testing
JUnit||Java
Pytest||Python
Jest||JavaScript
Jira|atlassian jira|
Confluence||
Figma||
Sketch|=Sketch|
Adobe XD||
Photoshop|adobe photoshop|
Illustrator|adobe illustrator|
InDesign||
After Effects||
Premiere Pro|adobe premiere|
AutoCAD|auto cad|
SolidWorks||
Revit||
CATIA||
ANSYS||
Embedded Systems|embedded c, embedded software|
IoT|internet of things|
PLC|plc programming|
Verilog|vhdl, systemverilog|
Cybersecurity|cyber security, information security, infosec|
Penetration Testing|pentesting, pen testing, ethical hacking|Cybersecurity
SIEM|=SIEM|Cybersecurity
IAM|identity and access management|
OAuth|oauth2, oauth 2.0|
Blockchain|web3|
Solidity||Blockchain
Unity|unity3d, =Unity|
Unreal Engine||
System Design|distributed systems, software architecture|
Data Structures|algorithms, data structures and algorithms, dsa|
Object-Oriented Programming|oop, oops, object oriented programming, object oriented design|
Design Patterns||
UiPath||RPA
RPA|robotic process automation, automation anywhere, blue prism|
Power Automate||
Power Apps|powerapps|
SharePoint||
WordPress||
Shopify||
Magento||
Google Analytics|ga4|
Google Ads|google adwords|PPC
"""

PROFESSIONAL = """
Project Management|project manager, pmp|
Program Management|programme management|Project Management
Product Management|product manager, product strategy|
Product Roadmap|roadmapping, roadmaps|
Agile|agile methodology, agile methodologies|
Scrum|scrum master|Agile
Kanban||Agile
Business Analysis|business analyst|
Requirements Gathering|requirement gathering, requirement analysis, requirements analysis|
Stakeholder Management|stakeholder engagement|
Process Improvement|process optimization, process optimisation|
Six Sigma|lean six sigma|Process Improvement
Change Management||
Risk Management|risk assessment|
Vendor Management||
Procurement|strategic sourcing|
Supply Chain|supply chain management, scm|
Inventory Management|inventory control|
Logistics|warehouse management|
Operations Management|operations manager|
Team Leadership|team lead, team management, people management, leading teams, leadership|
Mentoring|coaching|
Communication|communication skills, verbal and written|
Presentation|presentation skills|
Negotiation|negotiation skills|
Problem Solving|problem-solving|
Critical Thinking||
Time Management||
Collaboration|teamwork, cross-functional|
Customer Service|customer support, client servicing|
Customer Success||
Technical Support|it support, helpdesk, help desk, desktop support|
ITIL||
Sales|sales experience, field sales, sales targets|
Business Development||Sales
Lead Generation|prospecting|Sales
Inside Sales|telesales, tele sales|Sales
B2B Sales||Sales
Account Management|key account management|
Marketing||
Digital Marketing|online marketing|Marketing
SEO|search engine optimization, search engine optimisation|Digital Marketing
SEM|search engine marketing|Digital Marketing
PPC|pay per click, paid search|Digital Marketing
Social Media Marketing|social media management|Digital Marketing
Content Marketing|content strategy|Marketing
Content Writing|copywriting, content creation|
Technical Writing|technical documentation|
Email Marketing||Digital Marketing
Brand Management|branding|Marketing
Market Research||
Public Relations||
Event Management|event planning|
Graphic Design||
UI Design|user interface design, ui/ux, ui ux|
UX Design|user experience design, ux/ui|
UX Research|user research, usability testing|
Wireframing|prototyping|
Video Editing||
Recruitment|talent acquisition, recruiting|
Human Resources|hr operations, hr management, hr generalist|
Payroll|payroll processing|
Employee Relations|employee engagement|
Onboarding|=Onboarding|
Performance Management|performance appraisal|
Training and Development|learning and development, l&d|
Labour Law|labor law, statutory compliance|
Accounting|bookkeeping, general ledger|
Accounts Payable||Accounting
Accounts Receivable||Accounting
Financial Analysis|financial analyst|
Financial Modeling|financial modelling|Financial Analysis
Financial Reporting|mis reporting|
Budgeting|forecasting, fp&a|
Auditing|internal audit, statutory audit|
Taxation|gst, income tax, tds|
IFRS|ind as, gaap|Accounting
Investment Banking||
Equity Research||
Credit Analysis|credit risk, underwriting|
Insurance|claims processing|
Compliance|regulatory compliance|
KYC|anti money laundering, aml|Compliance
Legal Research|legal drafting|
Contract Management|contract drafting|
Teaching|lesson planning, classroom management|
Curriculum Development|instructional design|
Nursing|patient care|
Clinical Research|clinical trials|
Medical Coding|icd-10|
Pharmacovigilance||
Quality Control|quality inspection|
Data Entry||
"""


@dataclass
class Skill:
    name: str
    kind: str
    aliases: list[str]
    implies: list[str] = field(default_factory=list)

    @property
    def key(self) -> str:
        return skill_key(self.name)


def skill_key(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())[:100]


def _load() -> dict[str, Skill]:
    out: dict[str, Skill] = {}
    for kind, block in (("technical", TECHNICAL), ("professional", PROFESSIONAL)):
        for line in block.strip().splitlines():
            name, aliases, implies = (line.split("|") + ["", ""])[:3]
            out[skill_key(name)] = Skill(
                name, kind, [a.strip() for a in aliases.split(",") if a.strip()],
                [skill_key(i) for i in implies.split(",") if i.strip()])
    return out


SKILLS = _load()
_AMBIGUOUS = {"c", "go", "r", "rust", "swift", "sketch", "unity", "dbt", "siem", "onboarding"}
_exact: dict[str, str] = {}
_folded: dict[str, str] = {}
for _k, _s in SKILLS.items():
    if _k not in _AMBIGUOUS:
        _folded[_k] = _k
    for _a in _s.aliases:
        if _a.startswith("="):
            _exact[_a[1:]] = _k
        else:
            _folded[_a.lower()] = _k


def _alternation(words) -> str:
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))


# Boundaries that respect names such as C++, C#, .NET and Node.js.
_L, _R = r"(?<![A-Za-z0-9+#])", r"(?![A-Za-z0-9+#]|\.[A-Za-z])"
_RE_FOLDED = re.compile(_L + "(" + _alternation(_folded) + ")" + _R, re.I)
_RE_EXACT = re.compile(r"(?<![A-Za-z0-9+#&/.'’-])(" + _alternation(_exact) + r")(?![A-Za-z0-9+#&'’]|[.-][A-Za-z])")
_GO_OK = re.compile(r"\b(golang|programming|language|developer|engineer|backend|microservice|python|java|rust|kubernetes|docker|kotlin|swiftui|ios|xcode|objective|sql|statistic|unity|game)", re.I)


def canonical(name: str) -> Skill:
    """The known skill for a name or alias, or a new free-form one."""
    n = name.strip()
    k = _exact.get(n) or _folded.get(n.lower()) or (skill_key(n) if skill_key(n) in SKILLS else None)
    return SKILLS[k] if k else Skill(n[:100], "technical", [])


def find_skills(text: str) -> dict[str, int]:
    """Known skills in a text, mapped to the position where each first appears."""
    found: dict[str, int] = {}
    for m in _RE_FOLDED.finditer(text):
        found.setdefault(_folded[m.group(1).lower()], m.start())
    for m in _RE_EXACT.finditer(text):
        # One-letter and dictionary-word names count only near other programming words.
        near = text[max(0, m.start() - 80): m.end() + 80].replace(m.group(1), " ")
        if _GO_OK.search(near) or (m.group(1) not in ("Go", "C", "R", "Swift", "Rust", "Unity")):
            found.setdefault(_exact[m.group(1)], m.start())
    return found


def skill_count(key: str, text: str) -> list[str]:
    """Every mention of one known skill, under any of its names."""
    s = SKILLS[key]
    return re.findall(_L + "(?:" + _alternation([s.name, *[a.lstrip("=") for a in s.aliases]]) + ")" + _R, text, re.I)


def mentions(text_folded: str, phrase: str) -> bool:
    return re.search(_L + re.escape(phrase.lower()) + _R, text_folded) is not None


def expand(keys) -> set[str]:
    """Adds everything the given skills imply."""
    out, todo = set(), list(keys)
    while todo:
        k = todo.pop()
        if k not in out:
            out.add(k)
            if k in SKILLS:
                todo += SKILLS[k].implies
    return out


# --------------------------------------------------------------------------- education
DEGREES = {1: "High school", 2: "Diploma", 3: "Bachelor's degree", 4: "Master's degree", 5: "Doctorate"}
_DEGREE_RE = [
    (5, re.compile(r"\b(ph\.?\s?d|doctorate|doctoral)\b", re.I)),
    (4, re.compile(r"\b(master'?s?\s+(?:degree|of|in)|masters|m\.?\s?tech|m\.?sc|mba|mca|m\.?com|pgdm|post[- ]?graduat\w*)\b|(?-i:\bM\.?[SAE]\.?(?=\s+(?:in|degree)\b)|\bM\.E\.)", re.I)),
    (3, re.compile(r"\b(bachelor'?s?|b\.?\s?tech|b\.?sc|bca|bba|b\.?com|undergraduate degree|graduate degree|graduation|any graduate|university degree|college degree)\b|(?-i:\bB\.?[SAE]\.?(?=\s+(?:in|degree)\b|\s*/)|\bB\.E\.?|\bBE\b(?=\s*[/(,-]))", re.I)),
    (2, re.compile(r"\b(diploma|associate'?s? degree|polytechnic)\b", re.I)),
    (1, re.compile(r"\b(high school|12th|hsc|higher secondary|intermediate \(|10\+2)\b", re.I)),
]


def degrees_in(text: str) -> list[int]:
    return [level for level, rx in _DEGREE_RE if rx.search(text)]


# --------------------------------------------------------------------------- industries
INDUSTRIES = {
    "Information Technology": "saas, software company, software development, it services, information technology, cloud services, software products",
    "Banking & Finance": "banking, bank, financial services, fintech, investment, capital markets, payments, lending, nbfc, wealth management",
    "Insurance": "insurance, insurtech, underwriting",
    "Healthcare": "healthcare, health care, hospital, medical, healthtech, clinical, patient",
    "Pharma & Biotech": "pharmaceutical, pharma, biotech, biotechnology, life sciences",
    "E-commerce & Retail": "e-commerce, ecommerce, retail, marketplace, consumer goods, fmcg, d2c",
    "Education": "education, edtech, university, e-learning, school",
    "Manufacturing": "manufacturing, factory, industrial, production plant",
    "Automotive": "automotive, automobile, electric vehicle, vehicles",
    "Telecommunications": "telecom, telecommunications, 5g",
    "Media & Entertainment": "media, entertainment, publishing, streaming, gaming, games",
    "Advertising & Marketing": "advertising, marketing agency, adtech, martech",
    "Travel & Hospitality": "travel, hospitality, hotel, airline, tourism",
    "Logistics & Supply Chain": "logistics, shipping, freight, supply chain, transportation",
    "Energy & Utilities": "energy, oil and gas, renewable, solar, utilities, power generation",
    "Real Estate & Construction": "real estate, construction, infrastructure projects, proptech",
    "Consulting": "consulting, consultancy, advisory services",
    "Government & Public Sector": "government, public sector, defence, defense",
    "Human Resources & Staffing": "staffing, recruitment agency, hr tech, hrtech, talent platform",
    "Cybersecurity": "cybersecurity, cyber security, security company",
    "Artificial Intelligence": "artificial intelligence, ai company, ai platform, ai startup, foundation models",
    "Non-profit": "non-profit, nonprofit, ngo, charity",
}
_INDUSTRY_RE = {n: re.compile(r"\b(" + _alternation([w.strip() for w in ws.split(",")]) + r")\b", re.I)
                for n, ws in INDUSTRIES.items()}


def industries_in(text: str, at_least: int = 2, top: int = 3) -> list[str]:
    counts = {n: len(rx.findall(text)) for n, rx in _INDUSTRY_RE.items()}
    return [n for n, c in sorted(counts.items(), key=lambda x: -x[1]) if c >= at_least][:top]


# --------------------------------------------------------------------------- places
COUNTRIES = {
    "IN": "india, bharat", "US": "united states, usa, u.s., united states of america, us", "GB": "united kingdom, uk, england, scotland, wales, great britain",
    "CA": "canada", "AU": "australia", "NZ": "new zealand", "IE": "ireland", "DE": "germany, deutschland, allemagne", "FR": "france",
    "NL": "netherlands, holland, nederland, pays-bas", "BE": "belgium, belgië, belgique, belgien", "AT": "austria, österreich", "CH": "switzerland, schweiz, suisse, svizzera", "ES": "spain, españa", "PT": "portugal", "IT": "italy, italia",
    "SE": "sweden", "NO": "norway", "DK": "denmark", "FI": "finland", "PL": "poland", "CZ": "czechia, czech republic", "HU": "hungary",
    "RO": "romania", "BG": "bulgaria", "GR": "greece", "UA": "ukraine", "TR": "turkey, türkiye", "IL": "israel",
    "AE": "united arab emirates, uae", "SA": "saudi arabia, ksa", "QA": "qatar", "KW": "kuwait", "BH": "bahrain", "OM": "oman",
    "EG": "egypt", "NG": "nigeria", "KE": "kenya", "ZA": "south africa", "GH": "ghana", "SG": "singapore", "MY": "malaysia",
    "ID": "indonesia", "PH": "philippines", "TH": "thailand", "VN": "vietnam", "HK": "hong kong", "TW": "taiwan", "JP": "japan",
    "KR": "south korea", "CN": "china", "LK": "sri lanka", "BD": "bangladesh", "NP": "nepal", "PK": "pakistan", "BR": "brazil",
    "MX": "mexico", "AR": "argentina", "CL": "chile", "CO": "colombia", "PE": "peru", "EE": "estonia", "LT": "lithuania", "LV": "latvia",
    "HR": "croatia", "RS": "serbia", "SK": "slovakia", "SI": "slovenia", "LU": "luxembourg", "CY": "cyprus", "MT": "malta",
}
_EUROPE = "IE DE FR NL BE AT ES PT IT SE DK FI PL CZ HU RO BG GR EE LT LV HR SK SI LU CY MT".split()
REGIONS = {
    "europe": _EUROPE + ["GB", "CH", "NO", "UA", "RS"], "european union": _EUROPE, "eu": _EUROPE,
    "emea": _EUROPE + ["GB", "CH", "NO", "UA", "RS", "TR", "IL", "AE", "SA", "QA", "KW", "BH", "OM", "EG", "NG", "KE", "ZA", "GH"],
    "apac": "IN AU NZ SG MY ID PH TH VN HK TW JP KR CN LK BD NP PK".split(),
    "asia": "IN SG MY ID PH TH VN HK TW JP KR CN LK BD NP PK".split(),
    "north america": ["US", "CA", "MX"], "latam": ["BR", "MX", "AR", "CL", "CO", "PE"],
    "latin america": ["BR", "MX", "AR", "CL", "CO", "PE"], "americas": ["US", "CA", "MX", "BR", "AR", "CL", "CO", "PE"],
    "middle east": ["AE", "SA", "QA", "KW", "BH", "OM", "IL", "EG"], "gcc": ["AE", "SA", "QA", "KW", "BH", "OM"],
    "africa": ["EG", "NG", "KE", "ZA", "GH"],
}
CITIES = {  # canonical city: (country, other names)
    "Bengaluru": ("IN", "bangalore"), "Hyderabad": ("IN", "secunderabad"), "Mumbai": ("IN", "bombay, navi mumbai, thane"),
    "Delhi": ("IN", "new delhi, delhi ncr, ncr"), "Gurugram": ("IN", "gurgaon"), "Noida": ("IN", "greater noida"),
    "Pune": ("IN", ""), "Chennai": ("IN", "madras"), "Kolkata": ("IN", "calcutta"), "Ahmedabad": ("IN", ""), "Jaipur": ("IN", ""),
    "Kochi": ("IN", "cochin"), "Coimbatore": ("IN", ""), "Indore": ("IN", ""), "Chandigarh": ("IN", "mohali"), "Visakhapatnam": ("IN", "vizag"),
    "Vijayawada": ("IN", ""), "Tirupati": ("IN", ""), "Thiruvananthapuram": ("IN", "trivandrum"), "Nagpur": ("IN", ""), "Lucknow": ("IN", ""), "Mysuru": ("IN", "mysore"),
    "Vadodara": ("IN", "baroda"), "Surat": ("IN", ""), "Bhubaneswar": ("IN", ""), "Mangaluru": ("IN", "mangalore"), "Bhopal": ("IN", ""),
    "New York": ("US", "nyc, new york city, brooklyn"), "San Francisco": ("US", "sf bay area, bay area"), "Seattle": ("US", ""), "Austin": ("US", ""),
    "Boston": ("US", ""), "Chicago": ("US", ""), "Los Angeles": ("US", ""), "Atlanta": ("US", ""), "Denver": ("US", ""), "Dallas": ("US", ""),
    "London": ("GB", ""), "Manchester": ("GB", ""), "Edinburgh": ("GB", ""), "Dublin": ("IE", ""), "Berlin": ("DE", ""), "Munich": ("DE", "münchen"),
    "Hamburg": ("DE", ""), "Frankfurt": ("DE", "frankfurt am main"), "Cologne": ("DE", "köln"), "Paris": ("FR", ""), "Amsterdam": ("NL", ""), "Barcelona": ("ES", ""), "Madrid": ("ES", ""),
    "Lisbon": ("PT", ""), "Zurich": ("CH", "zürich"), "Stockholm": ("SE", ""), "Copenhagen": ("DK", ""), "Warsaw": ("PL", ""),
    "Toronto": ("CA", ""), "Vancouver": ("CA", ""), "Montreal": ("CA", ""), "Sydney": ("AU", ""), "Melbourne": ("AU", ""), "Brisbane": ("AU", ""), "Perth": ("AU", ""),
    "Auckland": ("NZ", ""), "Singapore": ("SG", ""), "Dubai": ("AE", ""), "Abu Dhabi": ("AE", ""), "Riyadh": ("SA", ""), "Doha": ("QA", ""),
    "Kuala Lumpur": ("MY", ""), "Hong Kong": ("HK", ""), "Tokyo": ("JP", ""), "Tel Aviv": ("IL", ""),
}
_country_alias = {a.strip(): c for c, names in COUNTRIES.items() for a in names.split(",")}
_city_alias = {**{c.lower(): c for c in CITIES},
               **{a.strip(): c for c, (_, al) in CITIES.items() for a in al.split(",") if a.strip()}}
_RE_COUNTRY = re.compile(r"(?<![\w.])(" + _alternation(_country_alias) + r")(?![\w])", re.I)
_RE_REGION = re.compile(r"\b(" + _alternation(REGIONS) + r")\b", re.I)
_RE_CITY = re.compile(r"\b(" + _alternation(_city_alias) + r")\b", re.I)


def city_name(name: str) -> str:
    n = re.sub(r"\s+", " ", name.strip())
    return _city_alias.get(n.lower(), n.title() if n.islower() or n.isupper() else n)


def country_code(name: str) -> str | None:
    n = name.strip()
    return n.upper() if n.upper() in COUNTRIES else _country_alias.get(n.lower())


def country_name(code: str) -> str:
    names = COUNTRIES.get(code, code).split(",")[0]
    return " ".join(w if w in ("of",) else w.capitalize() for w in names.split())


def places_in(text: str) -> tuple[list[str], list[str]]:
    """(cities, ISO country codes) named in a location string."""
    cities = list(dict.fromkeys(_city_alias[m.lower()] for m in _RE_CITY.findall(text)))
    countries = [_country_alias[m.lower()] for m in _RE_COUNTRY.findall(text) if m != "us"]
    for r in _RE_REGION.findall(text):
        countries += REGIONS[r.lower()]
    countries += [CITIES[c][0] for c in cities]
    return cities, list(dict.fromkeys(countries))


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return re.sub(r"\s+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip().lower()
