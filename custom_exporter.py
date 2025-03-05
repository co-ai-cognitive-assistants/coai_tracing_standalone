from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
import json
import requests
import hashlib
import re


"""IMPORTANT NOTE
This is a barebones exporter compatible with Traceloop SDK. All the basics are implemented with detailed management of keys and attributes still missing
"""


# API endpoint for storing traces
STORAGE_API_URL = "https://lm3.hs-ansbach.de/tracing/api/store_trace"

class MongoDBExporter(SpanExporter):
    """
    Custom exporter that processes spans and sends them to a MongoDB backend via API.
    
    This exporter:
    - Transforms OpenTelemetry spans to the expected format
    - Extracts LLM prompts and responses using predefined patterns
    - Calls the API to store traces and spans in MongoDB
    """
    
    def __init__(self, user_id=None, project_id=None, api_key=None):
        """
        Initialize the exporter with user and project identifiers.
        
        Args:
            user_id: The user identifier for API authentication
            project_id: The project where traces will be stored
            api_key: Optional API key for authentication
        """
        self.user_id = user_id
        self.project_id = project_id
        self.api_key = api_key
        self.trace_ids = set()
    
    def export(self, spans):
        """
        Export the spans to MongoDB via API.
        
        Args:
            spans: The spans to export
            
        Returns:
            SpanExportResult indicating success or failure
        """
        try:
            for span in spans:
                # Convert span to dict format
                span_dict = json.loads(span.to_json())
                
                # Skip HTTP request spans
                if span_dict["name"] in ["GET", "POST"]:
                    continue
                
                # Process the span
                span_dict = self._process_span(span_dict)
                
                # Export to the API
                self._export_to_api(span_dict)
                
            return SpanExportResult.SUCCESS
        except Exception as e:
            print(f"Error exporting spans: {e}")
            return SpanExportResult.FAILURE
    
    def _process_span(self, span_dict):
        """
        Process a span dictionary to prepare it for export.
        
        Args:
            span_dict: The span dictionary to process
            
        Returns:
            The processed span dictionary
        """
        # Replace dots in keys with underscores
        span_dict = replace_dots_recursive(span_dict)
        
        # Extract LLM-specific attributes
        span_dict["attributes"]["output"] = extract_response(span_dict)
        span_dict["attributes"]["prompt"] = extract_prompt(span_dict)
        span_dict["attributes"]["model"] = extract_model(span_dict)
        
        return span_dict
    
    def _export_to_api(self, span_dict):
        """
        Export a span to the API.
        
        Args:
            span_dict: The span dictionary to export
        """
        trace_id = span_dict["context"]["trace_id"]
        key_hash = hashlib.sha256(self.api_key.encode("utf-8")).hexdigest() if self.api_key else None
        
        # Prepare the data payload
        if trace_id not in self.trace_ids:
            # If this is a new trace, include the trace information
            trace_dict = {
                "trace_id": trace_id,
                "access_token": self.api_key,
                "project_id": self.project_id
            }
            data = {"span": span_dict, "trace": trace_dict}
            self.trace_ids.add(trace_id)
        else:
            # Otherwise, just include the span
            data = {"span": span_dict}
        
        # Call the API
        response = requests.post(
            url=STORAGE_API_URL,
            params={
                "user_id": self.user_id,
                "project_id": self.project_id,
                "key_hash": key_hash
            },
            json=data
        )
        
        # Check if the request was successful
        if response.status_code != 200:
            print(f"API call failed: {response.status_code} - {response.text}")
    
    def shutdown(self):
        """Shut down the exporter."""
        pass
    
    def force_flush(self, timeout_millis=30000):
        """Force flush of any buffered spans."""
        return True

# Helper functions for extracting data from spans

# Patterns for identifying prompts, responses, and models
PROMPT_DEFINITIONS = [
    r'llm_prompts_\d+_content',
    r'gen_ai_prompt_\d+_content',
    r'openai_request_prompt'
]

RESPONSE_DEFINITIONS = [
    r'llm_completions_\d+_content',
    r'gen_ai_completion_\d+_content',
    r'openai_response_choices'
]

MODEL_DEFINITIONS = [
    "llm_response_model",
    "gen_ai_response_model",
    "openai_request_model"
]

def extract_response(span):
    """Extract the LLM response from a span."""
    response = ""
    for key in span["attributes"].keys():
        for pattern in RESPONSE_DEFINITIONS:
            if re.match(pattern, key):
                value = span["attributes"][key]
                if isinstance(value, str):
                    response += value
                else:
                    try:
                        response += json.dumps(value)
                    except:
                        response += str(value)
                response += "\n"
    return response

def extract_prompt(span):
    """Extract the LLM prompt from a span."""
    response = ""
    for key in span["attributes"].keys():
        for pattern in PROMPT_DEFINITIONS:
            if re.match(pattern, key):
                value = span["attributes"][key]
                if isinstance(value, list):
                    response += "\n".join(str(item) for item in value)
                else:
                    response += str(value)
                response += "\n"    
    if response == "":
        return "No Prompt Found"
    return response
    
def extract_model(span):
    """Extract the LLM model from a span."""
    model = ""
    for model_definition in MODEL_DEFINITIONS:
        if model_definition in span["attributes"].keys():
            model = span["attributes"][model_definition]
    return model

def replace_dots_recursive(obj):
    """
    MongoDB can't store keys that have dots in them. This function replaces dots with underscores.
    """
    if isinstance(obj, dict):
        return {key.replace('.', '_'): replace_dots_recursive(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [replace_dots_recursive(element) for element in obj]
    else:
        return obj