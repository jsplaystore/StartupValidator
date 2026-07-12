from flask import Flask, render_template, request, jsonify
from groq import Groq
import os
from dotenv import load_dotenv
import json
import re
from scraper import scrape_competitor_info
from scoring import compute_success
from market_research import research_market

load_dotenv()

app = Flask(__name__)
client = Groq(api_key=os.getenv('GROQ_API_KEY'))

def analyze_startup_idea(idea):
    """Use Groq API to analyze the startup idea"""

    prompt = f"""Analyze this startup idea in detail: "{idea}"

Provide a comprehensive analysis in the following JSON format:

{{
    "market_keywords": "2-4 words naming the established industry/market category this idea sits in, suitable for looking up a published market-size report (e.g. 'meal planning app', 'EV charging'). Not a description of the idea.",
    "competitors": ["EVERY significant direct competitor you can name, with a brief description. Do NOT pad to a target count: return 0 if the space is genuinely empty, or 12+ if it is crowded. The length of this list is a real signal."],
    "competition": {{
        "saturation": "how saturated the market is, 1-10 (1 = wide open, 10 = dominated by entrenched incumbents)",
        "moat_difficulty": "how hard it is for this idea to build a durable moat, 1-10"
    }},
    "market_size": {{
        "value": "estimated market size in dollars (human-readable, e.g. '$5.2 billion')",
        "value_usd": "estimated total addressable market as a plain integer number of dollars, no symbols or commas (e.g. 5200000000)",
        "growth_rate": "annual growth percentage (human-readable, e.g. '12% CAGR')",
        "growth_rate_pct": "annual growth as a plain number, no percent sign (e.g. 12)",
        "explanation": "brief explanation of market size"
    }},
    "weaknesses": ["ONLY the material weaknesses that genuinely threaten this idea. Do NOT pad to a target count. A strong idea may have 2; a doomed one may have 10."],
    "risk": {{
        "severity": "how severe the worst weakness is, 1-10 (10 = likely fatal)"
    }},
    "reach": {{
        "score": "what fraction of the total market this idea can realistically serve, 1-10 (1 = one small town or a tiny niche, 10 = global and horizontal)",
        "reasoning": "brief justification, considering geography, regulation, and niche constraints"
    }},
    "pricing_suggestions": {{
        "model": "the SINGLE pricing model that best fits THIS specific idea's economics",
        "tiers": ["concrete tiers WITH real price points, e.g. '$29/seat/mo' or '2.5% per transaction'"],
        "rationale": "why this model fits this idea's cost structure, buyer, and usage pattern"
    }},
    "likelihood_of_success": {{
        "score": "percentage (0-100)",
        "factors": ["key factors affecting success"],
        "reasoning": "detailed reasoning"
    }},
    "technical_difficulty": {{
        "score": "rating (1-10)",
        "challenges": ["main technical challenges"],
        "required_skills": ["key technical skills needed"]
    }},
    "monetization_score": {{
        "score": "rating (1-10)",
        "revenue_streams": ["potential revenue streams"],
        "analysis": "explanation of monetization potential"
    }},
    "sources": [
        {{
            "claim": "which specific figure or statement this backs (e.g. 'market size', 'growth rate')",
            "publisher": "the organization likely to have this data (e.g. Statista, Grand View Research, IBISWorld, Gartner, Census Bureau)",
            "detail": "report/dataset name and year if known, else the metric to look up",
            "search": "a concise Google search query a user could run to verify this figure"
        }}
    ]
}}

CRITICAL: The lengths of the "competitors" and "weaknesses" lists are used as
numeric inputs to a scoring model. Never pad them to hit a count, and never
truncate them. Return the true number you can justify. An idea in an empty
market should return few competitors; a crowded one should return many.

CALIBRATION — every 1-10 rating below feeds a scoring model. Do NOT default to
5-7. Use the full range. If you would rate two very different ideas the same,
you are miscalibrated. Anchor against these reference points:

  technical_difficulty: 1 = CRUD web app buildable in a weekend.
    5 = standard SaaS with integrations and auth. 8 = novel ML pipeline at scale.
    10 = unsolved fundamental research (fusion, error-corrected qubits, AGI).

  monetization: 1 = users will never pay and there is no ad inventory.
    5 = modest consumer subscription with weak retention.
    10 = enterprise contracts, high ACV, contractual lock-in.

  competition.saturation: 1 = no direct competitor exists; a genuinely new
    category. 5 = several players, clear room for a differentiated entrant.
    10 = Google/Amazon/Meta-scale incumbents own the entire space.

  competition.moat_difficulty: 1 = strong network effects, patents, or
    proprietary data. 5 = ordinary switching costs. 10 = a competitor could
    clone this in a weekend with no disadvantage.

  risk.severity: 1 = only cosmetic or fixable issues. 5 = serious but
    survivable execution risk. 10 = likely fatal (illegal, physically
    impossible, or nobody wants it).

  reach: 1 = one town or a single tiny niche. 3 = one country, narrow vertical.
    7 = multi-country, broad vertical. 10 = global and horizontal.
    An idea explicitly scoped to one town scores 1-2 even if its overall
    industry is large.

Provide 3-5 sources backing your market size, growth, and competitor claims.
Name real, well-known data publishers and give an accurate search query for each.
Do NOT invent specific URLs.

For pricing, do NOT default to freemium. Choose the ONE model whose economics
actually match this idea, from the full range: per-seat/per-user subscription,
usage/metered billing, transaction fee or marketplace take-rate (%), flat SaaS
tiers, one-time license or purchase, annual enterprise contract, commission,
ad-supported, hardware + service, revenue share, or freemium. Freemium is only
correct when marginal cost per free user is near zero AND there is a clear
paid-conversion trigger; otherwise pick something else and justify it.

Be specific, realistic, and data-driven in your analysis. Return ONLY the JSON object, no additional text."""

    try:
        completion = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {
                    "role": "system",
                    "content": "You are a startup analysis expert and a harsh, well-calibrated grader. "
                               "Your numeric ratings feed a scoring model, so they must discriminate "
                               "between ideas: use the full 1-10 range and avoid clustering at 5-7. "
                               "Always respond with valid JSON only."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.3,
            max_tokens=2500
        )

        response_text = completion.choices[0].message.content

        # Extract JSON from response (in case there's extra text)
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        if json_match:
            response_text = json_match.group(0)

        analysis = json.loads(response_text)
        return analysis

    except Exception as e:
        print(f"Error with Groq API: {e}")
        return {
            "error": str(e),
            "competitors": ["Error fetching data"],
            "market_size": {"value": "N/A", "growth_rate": "N/A", "explanation": "Error occurred"},
            "weaknesses": ["Could not analyze"],
            "pricing_suggestions": {"model": "N/A", "tiers": [], "rationale": "N/A"},
            "likelihood_of_success": {"score": "N/A", "factors": [], "reasoning": "Error occurred"},
            "technical_difficulty": {"score": "N/A", "challenges": [], "required_skills": []},
            "monetization_score": {"score": "N/A", "revenue_streams": [], "analysis": "Error occurred"},
            "sources": []
        }

def humanize_dollars(n):
    """5200000000.0 -> '$5.2 billion'"""
    if n >= 1e12:
        return f"${n / 1e12:.1f} trillion"
    if n >= 1e9:
        return f"${n / 1e9:.1f} billion"
    if n >= 1e6:
        return f"${n / 1e6:.0f} million"
    return f"${n:,.0f}"


def apply_market_research(analysis, idea):
    """Overwrite the LLM's market estimate with real scraped figures.

    Mutates `analysis` in place. If no figures are found, leaves the LLM's
    estimate alone and marks the market as unverified.
    """
    market = analysis.setdefault('market_size', {})
    keywords = analysis.get('market_keywords') or idea

    data = research_market(keywords)

    if not data:
        market['verified'] = False
        return

    market['verified'] = True
    market['value_usd'] = data['tam_usd']
    market['value'] = humanize_dollars(data['tam_usd'])
    market['source_domain'] = data['source_domain']
    market['source_url'] = data['source_url']
    market['search_query'] = data['query']
    market['n_figures'] = data['n_figures']

    if data['growth_pct'] is not None:
        market['growth_rate_pct'] = data['growth_pct']
        market['growth_rate'] = f"{data['growth_pct']}% CAGR"

    # Put the real, verified source at the top of the sources list.
    sources = analysis.setdefault('sources', [])
    if not isinstance(sources, list):
        sources = []
    sources.insert(0, {
        "claim": f"Market size {market['value']}"
                 + (f" · {market.get('growth_rate')}" if data['growth_pct'] is not None else ""),
        "publisher": data['source_domain'] or 'web search',
        "detail": f"Median of {data['n_figures']} published figures "
                  f"for \"{data['query']}\"",
        "search": data['query'],
        "url": data['source_url'],
        "verified": True,
    })
    analysis['sources'] = sources


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/analyze', methods=['POST'])
def analyze():
    data = request.json
    startup_idea = data.get('idea', '')

    if not startup_idea:
        return jsonify({"error": "Please provide a startup idea"}), 400

    # Get AI analysis
    analysis = analyze_startup_idea(startup_idea)

    if 'error' not in analysis:
        # Replace the LLM's market guess with real figures scraped from
        # published market-research reports, when we can find them.
        apply_market_research(analysis, startup_idea)

        # Replace the LLM's flat success guess with a deterministic score computed
        # from the sub-signals (market, growth, monetization, competition, etc.)
        percent, breakdown = compute_success(analysis)
        analysis.setdefault('likelihood_of_success', {})
        analysis['likelihood_of_success']['score'] = percent
        analysis['likelihood_of_success']['breakdown'] = breakdown

    # Scrape competitor data if competitors were identified
    if 'competitors' in analysis and len(analysis['competitors']) > 0:
        competitor_data = scrape_competitor_info(analysis['competitors'][:3])  # Scrape top 3
        analysis['competitor_details'] = competitor_data

    return jsonify(analysis)

if __name__ == '__main__':
    app.run(debug=True, port=5000)
