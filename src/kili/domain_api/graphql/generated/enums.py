from kili.domain_api.graphql.partial import OpenEnum


class OrganizationRole(OpenEnum):
    ADMIN = "ADMIN"
    PROJECT_CREATOR = "PROJECT_CREATOR"
    USER = "USER"


class UserStatus(OpenEnum):
    PENDING = "PENDING"
    CREATED = "CREATED"


class Status(OpenEnum):
    TODO = "TODO"
    ONGOING = "ONGOING"
    LABELED = "LABELED"
    REVIEWED = "REVIEWED"
    TO_REVIEW = "TO_REVIEW"


class StepStatus(OpenEnum):
    TO_DO = "TO_DO"
    IN_PROGRESS = "IN_PROGRESS"
    PARTIALLY_DONE = "PARTIALLY_DONE"
    REWORK = "REWORK"
    DONE = "DONE"
    SKIPPED = "SKIPPED"
    DOING = "DOING"
    REDO = "REDO"


class Granularity(OpenEnum):
    HOUR = "HOUR"
    DAY = "DAY"
    WEEK = "WEEK"
    MONTH = "MONTH"
    YEAR = "YEAR"


class LabelType(OpenEnum):
    AUTOSAVE = "AUTOSAVE"
    DEFAULT = "DEFAULT"
    HONEYPOT = "HONEYPOT"
    INFERENCE = "INFERENCE"
    PREDICTION = "PREDICTION"
    REVIEW = "REVIEW"


class ChatItemRole(OpenEnum):
    USER = "USER"
    SYSTEM = "SYSTEM"
    ASSISTANT = "ASSISTANT"
    TOOL = "TOOL"


class LicenseCountingMode(OpenEnum):
    ALL_ANNOTATIONS = "ALL_ANNOTATIONS"
    ROOT_ANNOTATIONS = "ROOT_ANNOTATIONS"


class LicenseType(OpenEnum):
    DISCOVERY = "DISCOVERY"
    FREEMIUM = "FREEMIUM"
    COMMUNITY = "COMMUNITY"
    PAID = "PAID"


class OrganizationMetricName(OpenEnum):
    INTERACTIVE_SEGMENTATION = "INTERACTIVE_SEGMENTATION"
    LABELED_ASSETS = "LABELED_ASSETS"
    LABELING_TIME = "LABELING_TIME"
    NUMBER_OF_ANNOTATIONS = "NUMBER_OF_ANNOTATIONS"
    ROOT_NUMBER_OF_ANNOTATIONS = "ROOT_NUMBER_OF_ANNOTATIONS"
    REVIEW_TIME = "REVIEW_TIME"
    VIDEO_TRACKING = "VIDEO_TRACKING"


class LogType(OpenEnum):
    error = "error"
    warn = "warn"
    debug = "debug"
    info = "info"


class PluginHandlerType(OpenEnum):
    onCustomInterfaceClick = "onCustomInterfaceClick"
    onProjectUpdated = "onProjectUpdated"
    onReview = "onReview"
    onSendBackToQueue = "onSendBackToQueue"
    onSubmit = "onSubmit"


class IssueStatus(OpenEnum):
    OPEN = "OPEN"
    SOLVED = "SOLVED"
    CANCELLED = "CANCELLED"


class IssueType(OpenEnum):
    ISSUE = "ISSUE"
    QUESTION = "QUESTION"


class NotificationStatus(OpenEnum):
    FAILURE = "FAILURE"
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"


class StepType(OpenEnum):
    REVIEW = "REVIEW"
    DEFAULT = "DEFAULT"


class UploadType(OpenEnum):
    NATIVE_VIDEO = "NATIVE_VIDEO"
    FRAME_VIDEO = "FRAME_VIDEO"
    GEO_SATELLITE = "GEO_SATELLITE"
    TILED_IMAGE = "TILED_IMAGE"


class DataDifferenceType(OpenEnum):
    ADD = "ADD"
    REMOVE = "REMOVE"


class DataIntegrationPlatform(OpenEnum):
    AWS = "AWS"
    Azure = "Azure"
    CustomS3 = "CustomS3"
    GCP = "GCP"


class DataIntegrationStatus(OpenEnum):
    CONNECTED = "CONNECTED"
    DISCONNECTED = "DISCONNECTED"
    CHECKING = "CHECKING"


class ProjectUserStatus(OpenEnum):
    ACTIVATED = "ACTIVATED"
    ORG_ADMIN = "ORG_ADMIN"


class ProjectRole(OpenEnum):
    ADMIN = "ADMIN"
    TEAM_MANAGER = "TEAM_MANAGER"
    REVIEWER = "REVIEWER"
    LABELER = "LABELER"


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


class ComplianceTag(OpenEnum):
    PHI = "PHI"
    PII = "PII"


class WorkflowVersion(OpenEnum):
    V1 = "V1"
    V2 = "V2"
    V3 = "V3"


class DemoProjectType(OpenEnum):
    DEMO_AGENT_BANK_ASSISTANT = "DEMO_AGENT_BANK_ASSISTANT"
    DEMO_AGENT_COMPUTER_USE = "DEMO_AGENT_COMPUTER_USE"
    DEMO_AGENT_INSURANCE_CLAIMS = "DEMO_AGENT_INSURANCE_CLAIMS"
    DEMO_COMPUTER_VISION_TUTORIAL = "DEMO_COMPUTER_VISION_TUTORIAL"
    DEMO_TEXT_TUTORIAL = "DEMO_TEXT_TUTORIAL"
    DEMO_PDF_TUTORIAL = "DEMO_PDF_TUTORIAL"
    VIDEO_FRAME_OBJECT_TRACKING = "VIDEO_FRAME_OBJECT_TRACKING"
    DEMO_SEGMENTATION_COCO = "DEMO_SEGMENTATION_COCO"
    DEMO_NER = "DEMO_NER"
    DEMO_ID_OCR = "DEMO_ID_OCR"
    DEMO_REVIEWS = "DEMO_REVIEWS"
    DEMO_OCR = "DEMO_OCR"
    DEMO_NER_TWEETS = "DEMO_NER_TWEETS"
    DEMO_PLASTIC = "DEMO_PLASTIC"
    DEMO_CHATBOT = "DEMO_CHATBOT"
    DEMO_PDF = "DEMO_PDF"
    DEMO_ANIMALS = "DEMO_ANIMALS"
    DEMO_LLM = "DEMO_LLM"
    DEMO_LLM_INSTR_FOLLOWING = "DEMO_LLM_INSTR_FOLLOWING"
    DEMO_SEGMENTATION = "DEMO_SEGMENTATION"
    DEMO_GEOSPATIAL = "DEMO_GEOSPATIAL"
    DEMO_AUDIO = "DEMO_AUDIO"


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
