# coding=utf-8
from skybluetech_scripts.tooldelta.extensions.typing import Generic, TypeVar
from .define import RecipeBase

T = TypeVar("T", bound=tuple)
RT = TypeVar("RT", bound=RecipeBase)

_global_change_listeners = []  # type: list
_global_batch_depth = 0
_global_batch_collections = []  # type: list


def AddRecipesChangedListener(callback):
    """
    订阅任意已登记配方集合的变更事件：callback(collection, action, *args)。
    """
    if callback not in _global_change_listeners:
        _global_change_listeners.append(callback)


def RemoveRecipesChangedListener(callback):
    if callback in _global_change_listeners:
        _global_change_listeners.remove(callback)


class BatchRecipeUpdates(object):
    """
    合并多次配方增删改通知，在退出最外层上下文时按集合各派发一次 batch 事件。
    """

    def __enter__(self):
        global _global_batch_depth
        _global_batch_depth += 1
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        global _global_batch_depth
        _global_batch_depth = max(0, _global_batch_depth - 1)
        if _global_batch_depth == 0 and _global_batch_collections:
            pending = list(_global_batch_collections)
            del _global_batch_collections[:]
            for collection in pending:
                collection._dispatch_changed("batch")
        return False


class _CollectionBatchContext(object):
    def __init__(self, collection):
        self._collection = collection

    def __enter__(self):
        self._collection._batch_depth += 1
        return self._collection

    def __exit__(self, exc_type, exc_val, exc_tb):
        self._collection._batch_depth = max(0, self._collection._batch_depth - 1)
        if self._collection._batch_depth == 0 and self._collection._batch_dirty:
            self._collection._batch_dirty = False
            self._collection._notify_changed("batch")
        return False


class RecipesCollection(Generic[RT]):
    _registered_collections = {}  # type: dict[str, RecipesCollection]

    def __init__(self, collection_name, *recipes, **kwargs):
        # type: (str, RT, ...) -> None
        register = kwargs.pop("register", True)
        if kwargs:
            raise TypeError(
                "RecipesCollection() got unexpected keyword arguments: %s"
                % ", ".join(sorted(kwargs.keys()))
            )
        self.collection_name = collection_name
        self._recipes = list(recipes)
        self._register = bool(register) and collection_name != "???"
        self._listeners = []  # type: list
        self._batch_depth = 0
        self._batch_dirty = False

        if self._register:
            from .register import RegisterRecipe

            for recipe in self._recipes:
                RegisterRecipe(recipe, _from_collection=True)
            RecipesCollection._registered_collections[collection_name] = self

    def _is_recipe_referenced_elsewhere(self, recipe):
        # type: (RecipeBase) -> bool
        from .register import IsStandaloneRecipe

        if IsStandaloneRecipe(recipe):
            return True
        for other in RecipesCollection._registered_collections.values():
            if other is self:
                continue
            for existing in other._recipes:
                if existing is recipe:
                    return True
        return False

    def _unregister_if_unused(self, recipe):
        # type: (RecipeBase) -> None
        if not self._register:
            return
        for existing in self._recipes:
            if existing is recipe:
                return
        if not self._is_recipe_referenced_elsewhere(recipe):
            from .register import UnregisterRecipe

            UnregisterRecipe(recipe, _from_collection=True)

    def _dispatch_changed(self, action, *args):
        for listener in list(self._listeners):
            listener(self, action, *args)
        if self._register:
            for listener in list(_global_change_listeners):
                listener(self, action, *args)

    def _notify_changed(self, action, *args):
        if self._batch_depth > 0:
            self._batch_dirty = True
            return
        if _global_batch_depth > 0:
            if self not in _global_batch_collections:
                _global_batch_collections.append(self)
            return
        self._dispatch_changed(action, *args)

    def subscribe(self, callback):
        """订阅当前集合的配方变更：callback(collection, action, *args)。"""
        if callback not in self._listeners:
            self._listeners.append(callback)

    def unsubscribe(self, callback):
        if callback in self._listeners:
            self._listeners.remove(callback)

    def batch_update(self):
        return _CollectionBatchContext(self)

    def add_recipe(self, recipe):
        # type: (RT) -> None
        self._recipes.append(recipe)
        if self._register:
            from .register import RegisterRecipe

            RegisterRecipe(recipe, _from_collection=True)
        self._notify_changed("add", recipe)

    def remove_recipe(self, recipe):
        # type: (RT) -> None
        self._recipes.remove(recipe)
        self._unregister_if_unused(recipe)
        self._notify_changed("remove", recipe)

    def replace_recipe(self, old_recipe, new_recipe):
        # type: (RT, RT) -> None
        index = self._recipes.index(old_recipe)
        self._recipes[index] = new_recipe
        if self._register:
            from .register import RegisterRecipe

            self._unregister_if_unused(old_recipe)
            RegisterRecipe(new_recipe, _from_collection=True)
        self._notify_changed("replace", old_recipe, new_recipe)

    def set_recipes(self, recipes):
        # type: (object) -> None
        old_recipes = self._recipes
        self._recipes = list(recipes)
        if self._register:
            from .register import RegisterRecipe

            for old in old_recipes:
                self._unregister_if_unused(old)
            for recipe in self._recipes:
                RegisterRecipe(recipe, _from_collection=True)
        self._notify_changed("reset", None)

    def clear(self):
        # type: () -> None
        self.set_recipes(())

    def find_by_key(self, recipe_key):
        # type: (str) -> RT | None
        for recipe in self._recipes:
            getter = getattr(recipe, "GetRecipeKey", None)
            if getter is not None and getter() == recipe_key:
                return recipe
        return None

    def replace_by_key(self, recipe_key, new_recipe):
        # type: (str, RT) -> bool
        target = self.find_by_key(recipe_key)
        if target is None:
            return False
        self.replace_recipe(target, new_recipe)
        return True

    def remove_by_key(self, recipe_key):
        # type: (str) -> bool
        target = self.find_by_key(recipe_key)
        if target is None:
            return False
        self.remove_recipe(target)
        return True

    def copy(self):
        return RecipesCollection(self.collection_name, *self._recipes, register=False)

    @classmethod
    def get_collection(cls, collection_name):
        # type: (str) -> RecipesCollection[RecipeBase]
        return cls._registered_collections[collection_name]

    @classmethod
    def try_get_collection(cls, collection_name):
        # type: (str) -> RecipesCollection[RecipeBase] | None
        return cls._registered_collections.get(collection_name)

    @classmethod
    def get_collection_names(cls):
        # type: () -> list[str]
        return sorted(cls._registered_collections.keys())

    @classmethod
    def all_collections(cls):
        # type: () -> dict[str, RecipesCollection]
        return dict(cls._registered_collections)

    def list(self):
        return self._recipes[:]

    def __getitem__(self, index):
        # type: (int) -> RT
        return self._recipes[index]

    def __iter__(self):
        return iter(self._recipes)

    def __len__(self):
        return len(self._recipes)
