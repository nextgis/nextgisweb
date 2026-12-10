import classNames from "classnames";
import type {
  ComponentProps,
  ComponentPropsWithRef,
  FunctionComponent,
  PropsWithChildren,
  ReactNode,
  Ref,
} from "react";

import { useThemeVariables } from "@nextgisweb/gui/hook";
import { ScrollArea } from "@nextgisweb/gui/scroll";

import { PanelTitle } from "./PanelTitle";
import type { PanelTitleProps } from "./PanelTitle";

import "./PanelContainer.less";

export interface PanelContainerComponents {
  title?: FunctionComponent<PanelTitleProps>;
  prolog?: FunctionComponent<ComponentPropsWithRef<"div">>;
  content?: FunctionComponent<ComponentPropsWithRef<"div">>;
  epilog?: FunctionComponent<ComponentPropsWithRef<"div">>;
}

export function Padded({ className, ...props }: ComponentProps<"div">) {
  className = classNames(className, "ngw-webmap-panel-padded");
  return <div className={className} {...props} />;
}

export function Unpadded({ ...props }: ComponentProps<"div">) {
  return <div {...props} />;
}

export function PaddedScrollArea({
  className,
  ...props
}: ComponentProps<"div">) {
  className = classNames(className, "ngw-webmap-panel-padded");
  return <ScrollArea className={className} direction="vertical" {...props} />;
}

export function UnpaddedScrollArea({ ...props }: ComponentProps<"div">) {
  return <ScrollArea direction="vertical" {...props} />;
}

export interface PanelContainerProps extends PropsWithChildren {
  ref?: Ref<HTMLDivElement>;
  className?: string;
  title?: ReactNode;
  suffix?: ReactNode;
  close: () => void;
  prolog?: ReactNode;
  epilog?: ReactNode;
  sectionAccent?: boolean;
  components?: PanelContainerComponents;
}

export function PanelContainer({
  className,
  title,
  suffix,
  close,
  prolog,
  epilog,
  sectionAccent,
  components = {},
  children,
  ref,
}: PanelContainerProps) {
  const {
    title: Title = PanelTitle,
    prolog: Prolog = Padded,
    content: Content = Padded,
    epilog: Epilog = Padded,
  } = components;

  const themeVariables = useThemeVariables({
    "theme-color-border-secondary": "colorBorderSecondary",
  });

  return (
    <div
      ref={ref}
      className={classNames(
        "ngw-webmap-panel-container",
        { "ngw-webmap-panel-section-accent": sectionAccent },
        className
      )}
      style={themeVariables}
    >
      <Title
        className="ngw-webmap-panel-title"
        title={title}
        suffix={suffix}
        close={close}
      />
      {prolog && <Prolog className="ngw-webmap-panel-prolog">{prolog}</Prolog>}
      <Content className="ngw-webmap-panel-content">{children}</Content>
      {epilog && <Epilog className="ngw-webmap-panel-epilog">{epilog}</Epilog>}
    </div>
  );
}

PanelContainer.Padded = Padded;
PanelContainer.Unpadded = Unpadded;
PanelContainer.PaddedScrollArea = PaddedScrollArea;
PanelContainer.UnpaddedScrollArea = UnpaddedScrollArea;
