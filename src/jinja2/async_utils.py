import inspect
import typing as t
from functools import WRAPPER_ASSIGNMENTS
from functools import wraps

from markupsafe import Markup

from .utils import _PassArg
from .utils import pass_eval_context

if t.TYPE_CHECKING:
    import typing_extensions as te

V = t.TypeVar("V")


def async_variant(normal_func):  # type: ignore
    def decorator(async_func):  # type: ignore
        pass_arg = _PassArg.from_obj(normal_func)

        # need_eval_context: the wrapper needs pass_eval_context applied so
        # the compiler/runtime injects an EvalContext as args[0], giving
        # is_async() a consistent way to reach the environment.
        # This applies to truly undecorated functions (pass_arg is None)
        # and to functions already decorated with pass_eval_context.
        need_eval_context = pass_arg is None or pass_arg is _PassArg.eval_context

        # strip_eval_context: after using args[0] for the is_async check,
        # remove it before forwarding to the underlying function.  Only
        # strip for undecorated functions; pass_eval_context functions
        # declare eval_ctx as their own first parameter and must receive it.
        strip_eval_context = pass_arg is None

        if pass_arg is _PassArg.environment:

            def is_async(args: t.Any) -> bool:
                return t.cast(bool, args[0].is_async)

        elif pass_arg is _PassArg.context:

            def is_async(args: t.Any) -> bool:
                return t.cast(bool, args[0].environment.is_async)

        else:
            # For eval_context and undecorated functions, the first
            # argument is an EvalContext (injected by the wrapper or
            # the runtime), which provides access to the environment.
            def is_async(args: t.Any) -> bool:
                return t.cast(bool, args[0].environment.is_async)

        # Take the doc and annotations from the sync function, but the
        # name from the async function. Pallets-Sphinx-Themes
        # build_function_directive expects __wrapped__ to point to the
        # sync function.
        async_func_attrs = ("__module__", "__name__", "__qualname__")
        normal_func_attrs = tuple(set(WRAPPER_ASSIGNMENTS).difference(async_func_attrs))

        @wraps(normal_func, assigned=normal_func_attrs)
        @wraps(async_func, assigned=async_func_attrs, updated=())
        def wrapper(*args, **kwargs):  # type: ignore
            b = is_async(args)

            if strip_eval_context:
                args = args[1:]

            if b:
                return async_func(*args, **kwargs)

            return normal_func(*args, **kwargs)

        if need_eval_context:
            wrapper = pass_eval_context(wrapper)

        wrapper.jinja_async_variant = True  # type: ignore[attr-defined]
        return wrapper

    return decorator


# Primitive types that are known to never be awaitable. Used by
# auto_await to skip the costly inspect.isawaitable() call for the
# most common value types encountered in templates.  Markup is
# included because it is ubiquitous in autoescaped templates and
# is a plain str subclass.
_common_primitives = {
    int,
    float,
    bool,
    str,
    bytes,
    bytearray,
    list,
    dict,
    tuple,
    set,
    frozenset,
    type(None),
    Markup,
}


async def auto_await(value: t.Union[t.Awaitable["V"], "V"]) -> "V":
    # Avoid a costly call to isawaitable
    if type(value) in _common_primitives:
        return t.cast("V", value)

    if inspect.isawaitable(value):
        return await t.cast("t.Awaitable[V]", value)

    return value


class _IteratorToAsyncIterator(t.Generic[V]):
    def __init__(self, iterator: "t.Iterator[V]"):
        self._iterator = iterator

    def __aiter__(self) -> "te.Self":
        return self

    async def __anext__(self) -> V:
        try:
            return next(self._iterator)
        except StopIteration as e:
            raise StopAsyncIteration(e.value) from e


def auto_aiter(
    iterable: "t.AsyncIterable[V] | t.Iterable[V]",
) -> "t.AsyncIterator[V]":
    if hasattr(iterable, "__aiter__"):
        return iterable.__aiter__()
    else:
        return _IteratorToAsyncIterator(iter(iterable))


async def auto_to_list(
    value: "t.AsyncIterable[V] | t.Iterable[V]",
) -> list["V"]:
    # Fast path: avoid async iteration overhead for known sequence
    # types that are guaranteed to be synchronous collections.
    if isinstance(value, (list, tuple, set, frozenset)):
        return list(value)

    return [x async for x in auto_aiter(value)]
