# splent_feature_survey

The `survey` feature of a [SPLENT](https://splent.io) product line.

Native questionnaires. The panel builds a survey out of questions (a scale
between two bounds, short or long text, single or multiple choice, yes or no,
an email address), visitors fill it at `/survey/<slug>` without an account,
and the panel reads the answers back, counted per option and averaged for a
scale. An unpublished survey answers 404, and a survey whose `closes_at` has
passed says it is closed and takes no more answers. It needs `auth`.

A SPLENT feature is a Python package that a product composes with others.
Its models, routes, services, templates and hooks are registered when the
product starts. What this feature provides and requires is listed in the
`[tool.splent.contract]` section of `pyproject.toml`, which
`splent feature:contract --write` keeps in sync with the source.

## Access

| Who | What they get |
|---|---|
| Anyone, signed in or not | The form of a published survey at `/survey/<slug>` |
| `admin` and `staff` | Every screen under `/admin/surveys` and `/admin/questions`, to build, change and delete the surveys and read the answers, and the Surveys link in the sidebar |
| Any other account | 403 on those screens, and no link in the sidebar |

A visitor who is not signed in and opens an admin screen is sent to the login
page. The answers hold whatever the respondents typed, email addresses
included, so only the panel reads them.

The roles are `PANEL_ROLES` in `routes.py`. No setting changes them, and a
refinement cannot replace these views, because a route it adds may not
repeat one of theirs. Another feature can decide for these screens instead
by registering an access policy for the prefix `survey.admin` with
`register_access_policy` (splent_framework 1.20.0), for example to let a
group of accounts manage only this section. The policy answers True to let
an account in, False to refuse it, or None to leave the decision to the
roles. The sidebar link follows the roles alone, so an account a policy lets
in opens the screens by their address.

The `staff` role opens every panel screen that asks for `PANEL_ROLES`, not
only this one, so give it to an account trusted with all of them. An
account meant to manage only this section keeps the `user` role and gets in
through a policy.

## Use it in a product

```bash
splent feature:add splent_feature_survey
```

## Develop

```bash
splent feature:test splent_feature_survey
splent feature:contract splent_feature_survey
```

## Release

```bash
splent feature:release splent_feature_survey --dry-run --bump patch
splent feature:release splent_feature_survey
```

The first command rehearses the release and changes nothing. The second
publishes it to the git forge and to PyPI, and a PyPI version is permanent.
