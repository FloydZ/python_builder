# Development

## Installing for Development

To install the program in such a way that it is still editable from the source
tree, run the following from the repo's base directory:

```bash
pip install --editable . --group dev
```

For more information, refer to
[Installing Packages](https://packaging.python.org/tutorials/installing-packages/).

## Run Tests
```bash
pytest
```

## Uploading to PyPI

Releases are published to PyPI by `.github/workflows/publish.yml` when a
GitHub release is created. To build the artifacts locally:

```bash
python -m pip install --upgrade build
python -m build
```

For more information, refer to
[Packaging Projects](https://packaging.python.org/tutorials/packaging-projects/).

## Sphinx:
```bash
sphinx-apidoc -f -o source/ ../trees/
```
