# SearchMaster AEO skill

Free AI search visibility (AEO) audit for Claude Code, Cursor and other agents. It uses the [SearchMaster](https://searchmaster.app) MCP server to get a brand's rank against competitors across ChatGPT, Claude, Gemini, Grok and Perplexity, finds the third-party sources AI cites across several buyer questions (citation multipliers), and returns a fix list split into **OWN / CLAIM / EARN / CORRECT**.

No API key. Anonymous SearchMaster MCP use is free within a trial quota and a shared daily cap. MIT licensed.

## What it does

| Step | Output |
|---|---|
| Brand brief | `brand.json`: category, buyers, competitors (site + `find_competitors`) |
| Engine ranks | `check_ai_visibility`: brand and competitor rank per engine |
| Small brands | If the engines don't recognize the brand: unassisted baseline, then a grounded comparison against competitors |
| Buyer questions | 12-20 discovery prompts, category words vs buyer words |
| Citations | `scripts/citation_multipliers.py`: mentions per engine, cited URLs, citation multipliers |
| Site facts | robots.txt for AI crawlers, llms.txt (`generate_llms_txt` draft), `ranked_keywords` |
| Report | Verdict, scoreboard, multipliers, fix list by OWN / CLAIM / EARN / CORRECT |

## Install

### Claude Code

```
/plugin marketplace add alexsofronas/searchmaster-skill
/plugin install searchmaster-aeo@searchmaster
```

Or from a terminal:

```bash
claude plugin marketplace add alexsofronas/searchmaster-skill
claude plugin install searchmaster-aeo@searchmaster
```

Then ask: "run a SearchMaster AEO audit for example.com". The plugin bundles the SearchMaster MCP server.

### Cursor

Add the SearchMaster MCP server to `.cursor/mcp.json` (or `~/.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "searchmaster": {
      "url": "https://oowilxxepsyzpjnubyyk.supabase.co/functions/v1/get-top-competitors"
    }
  }
}
```

Add the skill to the project:

```bash
git clone --depth 1 https://github.com/alexsofronas/searchmaster-skill /tmp/searchmaster-skill
mkdir -p .cursor/skills && cp -R /tmp/searchmaster-skill/skills/searchmaster-aeo .cursor/skills/
```

Teams and Enterprise: import `https://github.com/alexsofronas/searchmaster-skill` as a team marketplace (Dashboard, Plugins). The repo ships `.cursor-plugin/marketplace.json`, `.cursor-plugin/plugin.json` and the Agent Plugins root `plugin.json` + `mcp.json`.

### Other agents

Point the agent at `skills/searchmaster-aeo/SKILL.md`. If it has no MCP support, the skill falls back to JSON-RPC over `curl`.

## MCP tools used

Endpoint: `https://oowilxxepsyzpjnubyyk.supabase.co/functions/v1/get-top-competitors`

- `check_ai_visibility` (company, industry?): rank vs competitors across 5 engines
- `find_competitors` (domain)
- `ranked_keywords` (domain, limit?)
- `generate_llms_txt` (domain)

## Scripts

`scripts/citation_multipliers.py` needs Python 3 only and sends nothing.

```bash
python3 skills/searchmaster-aeo/scripts/citation_multipliers.py searchmaster-aeo
```

## Privacy

The skill sends the brand name and domain you audit to the SearchMaster MCP server. See https://searchmaster.app/privacy.

## License

MIT
