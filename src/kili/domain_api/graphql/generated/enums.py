from kili.domain_api.graphql.partial import OpenEnum


class ChatItemRole(OpenEnum):
    ASSISTANT = "ASSISTANT"
    SYSTEM = "SYSTEM"
    TOOL = "TOOL"
    USER = "USER"


class ComplianceTag(OpenEnum):
    PHI = "PHI"
    PII = "PII"


class DataDifferenceType(OpenEnum):
    ADD = "ADD"
    REMOVE = "REMOVE"


class DataIntegrationPlatform(OpenEnum):
    AWS = "AWS"
    Azure = "Azure"
    CustomS3 = "CustomS3"
    GCP = "GCP"


class DataIntegrationStatus(OpenEnum):
    CHECKING = "CHECKING"
    CONNECTED = "CONNECTED"
    DISCONNECTED = "DISCONNECTED"


class DemoProjectType(OpenEnum):
    DEMO_AGENT_BANK_ASSISTANT = "DEMO_AGENT_BANK_ASSISTANT"
    DEMO_AGENT_COMPUTER_USE = "DEMO_AGENT_COMPUTER_USE"
    DEMO_AGENT_INSURANCE_CLAIMS = "DEMO_AGENT_INSURANCE_CLAIMS"
    DEMO_ANIMALS = "DEMO_ANIMALS"
    DEMO_AUDIO = "DEMO_AUDIO"
    DEMO_CHATBOT = "DEMO_CHATBOT"
    DEMO_COMPUTER_VISION_TUTORIAL = "DEMO_COMPUTER_VISION_TUTORIAL"
    DEMO_GEOSPATIAL = "DEMO_GEOSPATIAL"
    DEMO_ID_OCR = "DEMO_ID_OCR"
    DEMO_LLM = "DEMO_LLM"
    DEMO_LLM_INSTR_FOLLOWING = "DEMO_LLM_INSTR_FOLLOWING"
    DEMO_NER = "DEMO_NER"
    DEMO_NER_TWEETS = "DEMO_NER_TWEETS"
    DEMO_OCR = "DEMO_OCR"
    DEMO_PDF = "DEMO_PDF"
    DEMO_PDF_TUTORIAL = "DEMO_PDF_TUTORIAL"
    DEMO_PLASTIC = "DEMO_PLASTIC"
    DEMO_REVIEWS = "DEMO_REVIEWS"
    DEMO_SEGMENTATION = "DEMO_SEGMENTATION"
    DEMO_SEGMENTATION_COCO = "DEMO_SEGMENTATION_COCO"
    DEMO_TEXT_TUTORIAL = "DEMO_TEXT_TUTORIAL"
    VIDEO_FRAME_OBJECT_TRACKING = "VIDEO_FRAME_OBJECT_TRACKING"


class Granularity(OpenEnum):
    DAY = "DAY"
    HOUR = "HOUR"
    MONTH = "MONTH"
    WEEK = "WEEK"
    YEAR = "YEAR"


class InputType(OpenEnum):
    AUDIO = "AUDIO"
    GEOSPATIAL = "GEOSPATIAL"
    IMAGE = "IMAGE"
    LLM_INSTR_FOLLOWING = "LLM_INSTR_FOLLOWING"
    LLM_RLHF = "LLM_RLHF"
    LLM_STATIC = "LLM_STATIC"
    PDF = "PDF"
    TEXT = "TEXT"
    VIDEO = "VIDEO"


class IssueStatus(OpenEnum):
    CANCELLED = "CANCELLED"
    OPEN = "OPEN"
    SOLVED = "SOLVED"


class IssueType(OpenEnum):
    ISSUE = "ISSUE"
    QUESTION = "QUESTION"


class LabelType(OpenEnum):
    AUTOSAVE = "AUTOSAVE"
    DEFAULT = "DEFAULT"
    HONEYPOT = "HONEYPOT"
    INFERENCE = "INFERENCE"
    PREDICTION = "PREDICTION"
    REVIEW = "REVIEW"


class LicenseCountingMode(OpenEnum):
    ALL_ANNOTATIONS = "ALL_ANNOTATIONS"
    ROOT_ANNOTATIONS = "ROOT_ANNOTATIONS"


class LicenseType(OpenEnum):
    COMMUNITY = "COMMUNITY"
    DISCOVERY = "DISCOVERY"
    FREEMIUM = "FREEMIUM"
    PAID = "PAID"


class LogType(OpenEnum):
    debug = "debug"
    error = "error"
    info = "info"
    warn = "warn"


class NotificationStatus(OpenEnum):
    FAILURE = "FAILURE"
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"


class OrganizationMetricName(OpenEnum):
    INTERACTIVE_SEGMENTATION = "INTERACTIVE_SEGMENTATION"
    LABELED_ASSETS = "LABELED_ASSETS"
    LABELING_TIME = "LABELING_TIME"
    NUMBER_OF_ANNOTATIONS = "NUMBER_OF_ANNOTATIONS"
    REVIEW_TIME = "REVIEW_TIME"
    ROOT_NUMBER_OF_ANNOTATIONS = "ROOT_NUMBER_OF_ANNOTATIONS"
    VIDEO_TRACKING = "VIDEO_TRACKING"


class OrganizationRole(OpenEnum):
    ADMIN = "ADMIN"
    PROJECT_CREATOR = "PROJECT_CREATOR"
    USER = "USER"


class PluginHandlerType(OpenEnum):
    onCustomInterfaceClick = "onCustomInterfaceClick"
    onProjectUpdated = "onProjectUpdated"
    onReview = "onReview"
    onSendBackToQueue = "onSendBackToQueue"
    onSubmit = "onSubmit"


class ProjectRole(OpenEnum):
    ADMIN = "ADMIN"
    LABELER = "LABELER"
    REVIEWER = "REVIEWER"
    TEAM_MANAGER = "TEAM_MANAGER"


class ProjectUserStatus(OpenEnum):
    ACTIVATED = "ACTIVATED"
    ORG_ADMIN = "ORG_ADMIN"


class Status(OpenEnum):
    LABELED = "LABELED"
    ONGOING = "ONGOING"
    REVIEWED = "REVIEWED"
    TODO = "TODO"
    TO_REVIEW = "TO_REVIEW"


class StepStatus(OpenEnum):
    DOING = "DOING"
    DONE = "DONE"
    IN_PROGRESS = "IN_PROGRESS"
    PARTIALLY_DONE = "PARTIALLY_DONE"
    REDO = "REDO"
    REWORK = "REWORK"
    SKIPPED = "SKIPPED"
    TO_DO = "TO_DO"


class StepType(OpenEnum):
    DEFAULT = "DEFAULT"
    REVIEW = "REVIEW"


class UploadType(OpenEnum):
    FRAME_VIDEO = "FRAME_VIDEO"
    GEO_SATELLITE = "GEO_SATELLITE"
    NATIVE_VIDEO = "NATIVE_VIDEO"
    TILED_IMAGE = "TILED_IMAGE"


class UserStatus(OpenEnum):
    CREATED = "CREATED"
    PENDING = "PENDING"


class WorkflowVersion(OpenEnum):
    V1 = "V1"
    V2 = "V2"
    V3 = "V3"


__all__ = [
    "ChatItemRole",
    "ComplianceTag",
    "DataDifferenceType",
    "DataIntegrationPlatform",
    "DataIntegrationStatus",
    "DemoProjectType",
    "Granularity",
    "InputType",
    "IssueStatus",
    "IssueType",
    "LabelType",
    "LicenseCountingMode",
    "LicenseType",
    "LogType",
    "NotificationStatus",
    "OrganizationMetricName",
    "OrganizationRole",
    "PluginHandlerType",
    "ProjectRole",
    "ProjectUserStatus",
    "Status",
    "StepStatus",
    "StepType",
    "UploadType",
    "UserStatus",
    "WorkflowVersion",
]
