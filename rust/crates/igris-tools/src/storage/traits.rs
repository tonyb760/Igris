//! MemoryBackend trait for all storage backends.

use igris_core::{IgrisError, RetrievalResult};
use serde_json::Value;

pub trait MemoryBackend: Send + Sync {
    fn backend_id(&self) -> &str;
    fn store(
        &self,
        content: &str,
        source: &str,
        metadata: Option<&Value>,
    ) -> Result<String, IgrisError>;
    fn retrieve(
        &self,
        query: &str,
        top_k: usize,
    ) -> Result<Vec<RetrievalResult>, IgrisError>;
    fn delete(&self, doc_id: &str) -> Result<bool, IgrisError>;
    fn clear(&self) -> Result<(), IgrisError>;
    fn count(&self) -> Result<usize, IgrisError>;
}
