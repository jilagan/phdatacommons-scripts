/* QUERY_URL: read-only server database (only results reach the browser). ASK_URL: Gemini planner, which answers 503 until its key is set; the rule-based planner then takes over. */
window.PDC_CONFIG = { QUERY_URL: 'https://sdezvgwldlojltmbawil.supabase.co/functions/v1/pdc-query', ASK_URL: 'https://sdezvgwldlojltmbawil.supabase.co/functions/v1/pdc-ask', ASK_KEY: '' };
