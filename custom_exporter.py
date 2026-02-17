from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult
import json
import uuid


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
            print("exporting")
            for span in spans:
                # Convert span to dict format
                span_dict = json.loads(span.to_json())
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
        
        return span_dict
    
    def _export_to_api(self, span_dict):
        """
        Export a span to the API.
        
        Args:
            span_dict: The span dictionary to export
        """
        json.dump(span_dict, open(f"span_data_{uuid.uuid4()}.json", "w"), indent=4)
        
    def shutdown(self):
        """Shut down the exporter."""
        pass
    
    def force_flush(self, timeout_millis=30000):
        """Force flush of any buffered spans."""
        return True

# Helper functions for extracting data from spans

