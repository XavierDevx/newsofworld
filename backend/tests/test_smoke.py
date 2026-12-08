def test_package_imports() -> None:
    import now

    assert now.__name__ == "now"
