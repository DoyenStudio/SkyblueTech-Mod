# coding=utf-8
from .define import RecipeBase
from .storage import recipesFrom, recipesTo, recipesOf

recipes_registered = set()  # type: set[RecipeBase]
_standalone_recipes = set()  # type: set[RecipeBase]


def _index_add(recipe):
    # type: (RecipeBase) -> None
    if recipe in recipes_registered:
        return
    recipes_registered.add(recipe)
    for category, inputs in recipe.GetInputs().items():
        for input_id in inputs:
            recipesTo.setdefault(category, {}).setdefault(input_id, set()).add(recipe)
    for category, outputs in recipe.GetOutputs().items():
        for output_id in outputs:
            recipesFrom.setdefault(category, {}).setdefault(output_id, set()).add(recipe)
    recipesOf.setdefault(recipe.recipe_icon_id, set()).add(recipe)


def _discard_from_bucket(index, category, item_id, recipe):
    # type: (dict[str, dict[str, set[RecipeBase]]], str, str, RecipeBase) -> None
    cat_map = index.get(category)
    if not cat_map:
        return
    bucket = cat_map.get(item_id)
    if bucket is None:
        return
    bucket.discard(recipe)
    if not bucket:
        cat_map.pop(item_id, None)
    if not cat_map:
        index.pop(category, None)


def _index_remove(recipe):
    # type: (RecipeBase) -> None
    if recipe not in recipes_registered:
        return
    recipes_registered.discard(recipe)
    for category, inputs in recipe.GetInputs().items():
        for input_id in inputs:
            _discard_from_bucket(recipesTo, category, input_id, recipe)
    for category, outputs in recipe.GetOutputs().items():
        for output_id in outputs:
            _discard_from_bucket(recipesFrom, category, output_id, recipe)
    icon_bucket = recipesOf.get(recipe.recipe_icon_id)
    if icon_bucket is not None:
        icon_bucket.discard(recipe)
        if not icon_bucket:
            recipesOf.pop(recipe.recipe_icon_id, None)


def RegisterRecipe(recipe, _from_collection=False):
    # type: (RecipeBase, bool) -> None
    """
    注册配方。 如果把配方放入配方组内则无需额外注册。

    Args:
        recipe (RecipeBase): 配方对象
    """
    if not _from_collection:
        _standalone_recipes.add(recipe)
    _index_add(recipe)


def UnregisterRecipe(recipe, _from_collection=False):
    # type: (RecipeBase, bool) -> None
    """
    从 MiniJEI 输入/输出/分类索引中移除配方。
    """
    if not _from_collection:
        _standalone_recipes.discard(recipe)
    _index_remove(recipe)


def IsStandaloneRecipe(recipe):
    # type: (RecipeBase) -> bool
    return recipe in _standalone_recipes


def RebuildRecipeIndices():
    # type: () -> None
    """
    依据全部已登记集合与独立配方重建 MiniJEI 索引。
    """
    from .collection_define import RecipesCollection

    recipes_registered.clear()
    recipesTo.clear()
    recipesFrom.clear()
    recipesOf.clear()
    for recipe in list(_standalone_recipes):
        _index_add(recipe)
    for collection in RecipesCollection.all_collections().values():
        for recipe in collection:
            _index_add(recipe)
