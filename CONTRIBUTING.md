# Contributing

Welcome to the project!

We encourage contribution in a manner consistent with the [Code of Conduct].
The following will guide you through the process.

There are a number of ways you can contribute:

1. [Asking questions]
1. [Requesting features]
1. [Reporting bugs]
1. [Contributing code or documentation]

## License agreements

If your contribution modifies the Git repository, the following agreements must be established.

_Note:_ License agreements are only needed for adding, modifying and deleting artifacts kept within the repository.
In simple terms, license agreements are needed before pull requests can be accepted.
A license agreement is not needed for submitting feature requests, bug reports or other project management.

### Individual contributor license agreement

In order to contribute to this repository, an [Individual Contributor License Agreement (ICLA)] must be completed, submitted and accepted.

### Corporate contributor license agreement

If the contribution to this repository is on behalf of a company, a [Corporate Contributor License Agreement (CCLA)] must also be completed, submitted and accepted.

### Project license agreement

The license agreement for this repository is stated in the [LICENSE] file.

## Questions

Please do not use the GitHub issue tracker to submit questions.

Instead, email <support@senzing.com>.

## Feature requests

All feature requests are "GitHub issues".
To request a feature, create a [GitHub issue] in this repository.

## Bug reporting

All bug reports are "GitHub issues".
Before reporting on a bug, check to see if it has [already been reported].
To report a bug, create a [GitHub issue] in this repository.

## Contributing code or documentation

To contribute code or documentation to the repository, you must have [License agreements] in place.
This needs to be complete before a [Pull request] can be accepted.

### Setting up a development environment

```console
git clone https://github.com/Senzing/mapper-public-records.git
cd mapper-public-records
python -m venv .venv
source .venv/bin/activate
python -m pip install --requirement requirements.txt --requirement development-requirements.txt
python -m pip install --no-deps --editable .
```

### Coding conventions

- Python 3.11 or later, PEP 8, 120-character lines; `pylint $(git ls-files '*.py')` must be clean.
- Data, not code: source columns, labels, null values, selection rules and identifier types belong in the
  source's YAML, never in `mapper.py`.
- Identifiers follow the Senzing identifier crosswalk: an id the source labels is mapped as labelled; a type
  is inferred only when the source gives none; a generic id gets a blank `*_TYPE`; types are canonical
  upper-case tokens.
- Downloads are pinned: a new snapshot means a new `sha256` (and `bytes`) in `sources.yaml`.
- Every file ends with a newline.

### Testing

```console
pytest --cov=public_records --cov-report=term-missing
```

Tests use real implementations over small fixtures: no mocks, no network. Fixtures use neutral, invented
names; never real people. CI requires 100% coverage.

### Pull requests

Code in the main branch is modified via GitHub pull request.
Follow GitHub's [Creating a pull request from a branch] or
[Creating a pull request from a fork] instructions.

Accepting pull requests will be at the discretion of Senzing, Inc. and the repository owner(s).

[already been reported]: https://github.com/Senzing/mapper-public-records/issues
[Asking questions]: #questions
[Code of Conduct]: CODE_OF_CONDUCT.md
[Contributing code or documentation]: #contributing-code-or-documentation
[Corporate Contributor License Agreement (CCLA)]: .github/senzing-corporate-contributor-license-agreement.pdf
[Creating a pull request from a branch]: https://help.github.com/articles/creating-a-pull-request/
[Creating a pull request from a fork]: https://help.github.com/articles/creating-a-pull-request-from-a-fork/
[GitHub issue]: https://help.github.com/articles/creating-an-issue/
[Individual Contributor License Agreement (ICLA)]: .github/senzing-individual-contributor-license-agreement.pdf
[License agreements]: #license-agreements
[LICENSE]: LICENSE
[Pull request]: #pull-requests
[Reporting bugs]: #bug-reporting
[Requesting features]: #feature-requests
