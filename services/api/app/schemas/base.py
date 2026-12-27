from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    """Base for every response model.

    Fields with defaults are always serialised, so the OpenAPI schema marks them as required;
    generated frontend types then match what the API actually sends.
    """

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)
