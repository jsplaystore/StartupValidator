Startup Validator is a small web app that takes a one‑line startup pitch and turns it into a structured breakdown. It looks at things like market size, competition, monetization potential, technical difficulty, and general risk factors. It also produces a “likelihood of success” score based on a deterministic formula, not on LLM guesswork.

The flow is pretty simple: the user submits an idea, the Groq Llama 3.3 model analyzes it and returns JSON, and then a few Python modules refine that output. One grabs real market‑size numbers from search results, another computes the final score, and another scrapes competitor info. The frontend just displays everything cleanly.

Tech-wise, it’s a Flask backend with Groq for the AI part. Market data comes from Mojeek search results, which get parsed for dollar amounts and CAGR. Competitor info is scraped with BeautifulSoup and Requests. The UI is plain HTML/CSS/JS.

There are a couple limitations: some sites block scraping, and search results aren’t always consistent between runs. But overall, it gives a quick, research‑backed snapshot of whether a startup idea has legs.
