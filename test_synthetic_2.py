import jinja2


def test_join_filter_with_attribute_in_async_mode():
    """Test that the join filter works correctly with the attribute
    parameter when async mode is enabled."""
    env = jinja2.Environment(enable_async=True)
    tmpl = env.from_string("{{ users|join(', ', attribute='name') }}")
    result = tmpl.render(users=[{"name": "Alice"}, {"name": "Bob"}])
    assert result == "Alice, Bob"
