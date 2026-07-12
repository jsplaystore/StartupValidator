# Startup Validator

AI-powered startup idea analyzer. Given a one-line pitch, it returns a structured analysis: competitors, market size, weaknesses, pricing suggestions, and a computed likelihood-of-success score.

## Features

- Likelihood of success, computed deterministically from sub-scores (not just an LLM guess)
- Monetization score and technical difficulty rating
- Market size and growth rate, verified against real published figures where possible
- Competitor list with web-scraped details (website, description, pricing hints)
- Weaknesses and risk severity
- Pricing model suggestions with rationale

## Tech Stack

- Backend: Flask (Python)
- AI: Groq API (Llama 3.3 70B)
- Market data: scraped search results (Mojeek), parsed for dollar figures and CAGR
- Competitor scraping: BeautifulSoup, Requests
- Frontend: HTML, CSS, JavaScript

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Get a Groq API key

1. Go to https://console.groq.com
2. Sign up
3. Create an API key

### 3. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set:

```
GROQ_API_KEY=your_actual_groq_api_key_here
```

### 4. Run

```bash
python app.py
```

Open http://localhost:5000

## How It Works

1. User submits a startup idea via the web form.
2. Groq analyzes the idea across multiple dimensions and returns structured JSON.
3. `market_research.py` searches for real published market-size figures and overwrites the LLM's estimate when found.
4. `scoring.py` computes a deterministic success score from the sub-signals.
5. `scraper.py` scrapes basic info for the top competitors.
6. Results are rendered in the UI.

## Project Structure

```
StartupValidator/
├── app.py              # Flask backend
├── scoring.py           # Deterministic success scoring
├── market_research.py   # Real market-size lookup
├── scraper.py            # Competitor scraping
├── requirements.txt
├── .env.example
├── templates/
│   └── index.html
└── static/
    └── style.css
```

## Limitations

- Web scraping can be blocked by some sites
- Search results can vary run to run
- Groq API has rate limits on the free tier

## License

MIT
