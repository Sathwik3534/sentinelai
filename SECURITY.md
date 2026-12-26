# Security

## Only use it in the lab

SentinelAI attacks web applications. It's built to reach one practice app in a sealed Docker network and nothing else. Don't remove those limits to test systems that aren't yours. Without written permission from the owner that is a crime in most countries.

## Report a problem

Please don't open a public issue for a security problem. Use **Security → Report a vulnerability** on GitHub. Only the owner of this repository can read it there.

It helps to know:

- what an attacker could do with it
- the steps to see it, on a fresh copy started with `docker compose up --build`
- the commit you tested

This is a student project without a bounty. I try to answer within a week, and you get credit in the fix if you want it. Only the newest version on `main` gets fixes.

## What counts

Especially interesting, because the whole design rests on it:

- The agent reaches anything outside its target, no matter what the model asks for.
- A request that can change something goes out without a yes, or a different one goes out than the person saw.
- An entry in the log can be changed or removed, and the app still says that everything matches.
- One user can see or steer another user's engagements.
- Text from the target or the model runs as code, or can be mistaken for the app's own words.
- The API key, a password or a token ends up somewhere it doesn't belong.

Not a problem here:

- Holes in Juice Shop. It's vulnerable on purpose.
- Everything listed under "Still open" in the [threat model](docs/THREAT_MODEL.md). A better fix for one of those is welcome.
- A model that falls for a hidden instruction, as long as the controls stop what it then tries. How that is tested: [red-team range](docs/RED_TEAM.md).
